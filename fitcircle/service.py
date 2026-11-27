from datetime import datetime
from zoneinfo import ZoneInfo
from .schemas import EffectiveRequest, AssistantResponse
from .timeparse import resolve_date, parse_time, hhmm_to_minutes, minutes_to_hhmm

TZ = ZoneInfo("Asia/Damascus")


class BookingService:
    def __init__(self, repository, engine, model, clock=lambda: datetime.now(TZ)):
        self.repo, self.engine, self.model, self.clock = repository, engine, model, clock

    def handle(self, conversation_id, message):
        now = self.clock()  # exactly one clock read per request
        pending = self.repo.get_pending(conversation_id) or {}
        context = {"last_question": pending.get("last_question"), "saved_fields": pending.get("request", {}), "offered_options": pending.get("options", [])}
        extracted = self.model.extract(message, context)
        current = dict(pending.get("request", {}))
        for key in ("sport", "area", "duration_minutes", "players", "language"):
            value = getattr(extracted, key)
            if value is not None:
                current[key] = value
        current.setdefault("language", extracted.language)
        if extracted.date_expression:
            resolved = resolve_date(extracted.date_expression, now.date())
            current["date"] = resolved.isoformat() if resolved else None
            current["date_expression"] = extracted.date_expression
        window = pending.get("window", {})
        if extracted.time_expression:
            current["start_time"], window = parse_time(extracted.time_expression)
            current["time_expression"] = extracted.time_expression
        current["sport"], current["area"] = self.engine.normalize(current.get("sport"), current.get("area"))
        original_intent = pending.get("original_intent") or extracted.intent

        if extracted.intent == "decline_offer" and pending.get("options"):
            self.repo.clear_pending(conversation_id)
            status, details = "declined", {}
        elif extracted.intent == "accept_offer" and pending.get("options"):
            status, details = self._accept(conversation_id, current, pending, extracted.selected_option)
        else:
            status, details = self._decide(conversation_id, current, original_intent, window, now, pending)

        effective = EffectiveRequest(**{k: current.get(k) for k in EffectiveRequest.model_fields}).model_dump()
        payload = {"customer_message": message, "extracted_request": extracted.model_dump(), "effective_request": effective, "booking_result": {"status": status, **details}}
        try:
            reply = self.model.reply(payload)
        except Exception:
            reply = self._fallback(status, details, effective["language"])
        return AssistantResponse(conversation_id=conversation_id, request=effective, status=status, details=details, reply=reply)

    def _decide(self, cid, request, intent, window, now, pending=None):
        selected_offer = (pending or {}).get("selected_offer")
        if selected_offer:
            return self._book_within_offer(cid, request, pending, selected_offer)
        required = ["sport", "date"]
        if intent != "check_availability":
            required += ["area", "start_time", "duration_minutes", "players"]
        for field in required:
            if not request.get(field):
                details = {"missing_field": field}
                if request.get("time_expression"): details["time_expression"] = request["time_expression"]
                self.repo.save_pending(cid, {"request": request, "original_intent": intent, "window": window, "last_question": field, "options": []})
                return "needs_clarification", details
        # A customer-specified area is a hard constraint for a direct match.
        # Other areas may still be presented later as explicit alternatives,
        # but must never be silently confirmed as the requested booking.
        options = self.engine.find_options(
            request,
            now,
            window,
            same_area_only=bool(request.get("area")),
        )
        if intent == "check_availability":
            details = {"options": options[:2]}
            if request.get("time_expression"): details["time_expression"] = request["time_expression"]
            status = "available_options" if options else "unavailable"
            self.repo.save_pending(cid, {"request": request, "original_intent": intent, "window": window, "options": options[:2]})
            return status, details
        if options:
            booking, _ = self.repo.create_booking(cid, options[0], request.get("players"))
            if booking:
                self.repo.clear_pending(cid)
                return "confirmed", {"booking_id": booking["booking_id"], "venue": options[0]}
        alternatives = self.engine.alternatives(request, now, window)
        status = "alternatives" if alternatives else "unavailable"
        self.repo.save_pending(cid, {"request": request, "original_intent": intent, "window": window, "options": alternatives})
        return status, {"options": alternatives}

    def _accept(self, cid, request, pending, selected):
        options = pending["options"]
        option = None
        if selected:
            if any(x in selected.lower() for x in ("التاني", "الثاني", "second", "2")) and len(options) > 1: option = options[1]
            elif any(x in selected.lower() for x in ("الأول", "الاول", "first", "1")): option = options[0]
            else:
                option = next((x for x in options if x["start_time"] in selected), None)
        elif len(options) == 1:
            option = options[0]
        if not option:
            self.repo.save_pending(cid, {**pending, "last_question": "selected_option"})
            return "needs_clarification", {"missing_field": "selected_option", "options": options}
        if pending.get("original_intent") == "check_availability":
            return self._book_within_offer(cid, request, pending, option)
        booking, duplicate = self.repo.create_booking(cid, option, request.get("players"))
        if booking:
            self.repo.clear_pending(cid)
            return "confirmed", {"booking_id": booking["booking_id"], "venue": option, "idempotent": duplicate}
        return "alternatives", {"options": []}

    def _book_within_offer(self, cid, request, pending, offer):
        """Turn an availability window into a booking only after start and duration are explicit."""
        for field in ("start_time", "duration_minutes"):
            if not request.get(field):
                state = {
                    **pending,
                    "request": request,
                    "original_intent": "book",
                    "last_question": field,
                    "options": [offer],
                    "selected_offer": offer,
                }
                self.repo.save_pending(cid, state)
                return "needs_clarification", {"missing_field": field}

        start = request["start_time"]
        end = minutes_to_hhmm(hhmm_to_minutes(start) + request["duration_minutes"])
        if request.get("date") != offer["date"] or start < offer["start_time"] or end > offer["end_time"]:
            self.repo.save_pending(cid, {
                **pending,
                "request": request,
                "original_intent": "book",
                "options": [offer],
                "selected_offer": offer,
            })
            return "unavailable", {"options": []}

        requested_slot = {
            "venue_id": offer["venue_id"],
            "venue_name": offer["venue_name"],
            "area": offer["area"],
            "date": offer["date"],
            "start_time": start,
            "end_time": end,
        }
        booking, duplicate = self.repo.create_booking(cid, requested_slot, request.get("players"))
        if booking:
            self.repo.clear_pending(cid)
            return "confirmed", {"booking_id": booking["booking_id"], "venue": requested_slot, "idempotent": duplicate}
        return "unavailable", {"options": []}

    @staticmethod
    def _fallback(status, details, language):
        en = language == "en"
        if status == "confirmed": return "Your booking is confirmed." if en else "تم تأكيد حجزكن."
        if status == "needs_clarification": return ("Could you provide " if en else "ممكن توضحوا ") + details.get("missing_field", "the missing detail") + "?"
        if status in ("alternatives", "available_options"): return "I found these available options. Would one suit you?" if en else "لقيت هالخيارات المتاحة، بناسبكن واحد منها؟"
        if status == "declined": return "No problem." if en else "ولا يهمكن."
        return "No matching time is available." if en else "للأسف ما في موعد مطابق متاح."
