import json
from datetime import datetime, timedelta
from pathlib import Path
from .timeparse import hhmm_to_minutes, minutes_to_hhmm, is_past

WEEKDAY_NAMES = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


class BookingEngine:
    def __init__(self, repository, venues_path: Path):
        self.repository = repository
        self.venues = json.loads(venues_path.read_text(encoding="utf-8"))

    def normalize(self, sport, area):
        normalized_sport, normalized_area = sport, area
        for venue in self.venues:
            sport_values = [venue["sport"]["id"], venue["sport"]["ar"], venue["sport"]["en"], *venue["sport"]["aliases"]]
            area_values = [venue["area"]["ar"], venue["area"]["en"], *venue["area"]["aliases"]]
            if sport and any(v.lower() in sport.lower() or sport.lower() in v.lower() for v in sport_values):
                normalized_sport = venue["sport"]["ar"]
            if area and any(v.lower() in area.lower() or area.lower() in v.lower() for v in area_values):
                normalized_area = venue["area"]["ar"]
        return normalized_sport, normalized_area

    def find_options(self, request, now, window=None, same_area_only=False, limit=20, preferred_start=None):
        if not request.get("date") or not request.get("sport"):
            return []
        day = datetime.fromisoformat(request["date"]).date()
        if not 0 <= (day - now.date()).days <= 6:
            return []
        current_minute = 0
        if day == now.date():
            current_minute = now.hour * 60 + now.minute
            if now.second or now.microsecond:
                current_minute += 1
        sport, area = self.normalize(request.get("sport"), request.get("area"))
        duration = request.get("duration_minutes")
        requested_start = request.get("start_time")
        choices = []
        for venue in self.venues:
            if venue["sport"]["ar"] != sport or (request.get("players") and venue["capacity"] < request["players"]):
                continue
            area_match = not area or venue["area"]["ar"] == area
            if same_area_only and not area_match:
                continue
            for interval in venue["availability"]:
                if interval["weekday"] != WEEKDAY_NAMES[day.weekday()]:
                    continue
                free = self._subtract(interval["start"], interval["end"], self.repository.bookings(venue["id"], request["date"]))
                if requested_start and duration:
                    end = minutes_to_hhmm(hhmm_to_minutes(requested_start) + duration)
                    if any(a <= requested_start and end <= b for a, b in free) and not is_past(request["date"], requested_start, now):
                        choices.append(self._option(venue, request["date"], requested_start, end, area_match, request["language"]))
                elif duration:
                    lower = (window or {}).get("window_start", interval["start"])
                    upper = (window or {}).get("window_end", interval["end"])
                    for a, b in free:
                        earliest_start = max(hhmm_to_minutes(a), hhmm_to_minutes(lower), current_minute)
                        end_limit = min(hhmm_to_minutes(b), hhmm_to_minutes(upper))
                        latest_start = end_limit - duration
                        if preferred_start and earliest_start <= latest_start:
                            target = hhmm_to_minutes(preferred_start)
                            start = min(max(target, earliest_start), latest_start)
                        else:
                            start = earliest_start
                        if start <= latest_start and not is_past(request["date"], minutes_to_hhmm(start), now):
                            choices.append(self._option(venue, request["date"], minutes_to_hhmm(start), minutes_to_hhmm(start + duration), area_match, request["language"]))
                else:
                    for a, b in free:
                        start = max(
                            hhmm_to_minutes(a),
                            hhmm_to_minutes((window or {}).get("window_start", a)),
                            current_minute,
                        )
                        end = min(
                            hhmm_to_minutes(b),
                            hhmm_to_minutes((window or {}).get("window_end", b)),
                        )
                        if start < end and not is_past(request["date"], minutes_to_hhmm(start), now):
                            choices.append(self._option(venue, request["date"], minutes_to_hhmm(start), minutes_to_hhmm(end), area_match, request["language"]))
        choices.sort(key=lambda x: (not x.pop("_area_match"), x["date"], x["start_time"]))
        return choices[:limit]

    def alternatives(self, request, now, window=None):
        result = self.find_options(
            {**request, "start_time": None},
            now,
            window,
            limit=20,
            preferred_start=request.get("start_time"),
        )
        requested = hhmm_to_minutes(request["start_time"]) if request.get("start_time") else 0
        result.sort(key=lambda x: (x["area"] != request.get("area"), abs(hhmm_to_minutes(x["start_time"]) - requested)))
        return result[:2]

    @staticmethod
    def _subtract(start, end, bookings):
        parts = [(start, end)]
        for booking in bookings:
            updated = []
            for a, b in parts:
                if booking["start_time"] >= b or booking["end_time"] <= a:
                    updated.append((a, b))
                else:
                    if a < booking["start_time"]: updated.append((a, booking["start_time"]))
                    if booking["end_time"] < b: updated.append((booking["end_time"], b))
            parts = updated
        return parts

    @staticmethod
    def _option(venue, day, start, end, area_match, language):
        lang = "en" if language == "en" else "ar"
        return {"venue_id": venue["id"], "venue_name": venue["name"][lang], "area": venue["area"][lang], "date": day, "start_time": start, "end_time": end, "_area_match": area_match}
