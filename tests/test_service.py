from datetime import datetime
from fitcircle.service import TZ
from fitcircle.timeparse import resolve_date, parse_time
from conftest import extracted


def test_required_original_message_and_followup_keeps_area_for_alternative(make_service):
    service = make_service([
        extracted(sport="بادل", area="المزة", date_expression="بكرا", time_expression="الساعة 7 المسا", players=4),
        extracted(duration_minutes=90, intent="provide_details"),
    ])
    first = service.handle("najat-demo-01", "بدي احجز ملعب بادل بكرا الساعة 7 المسا بالمزة، نحنا 4")
    assert first.status == "needs_clarification"
    assert first.details == {"missing_field": "duration_minutes", "time_expression": "الساعة 7 المسا"}
    second = service.handle("najat-demo-01", "ساعة ونص")
    assert second.status == "alternatives"
    assert second.request.date == "2026-11-27"
    assert second.details["options"]
    assert second.details["options"][0]["area"] == "المزة"


def test_english_availability_does_not_book(make_service):
    service = make_service([extracted(sport="football", area="Malki", date_expression="Friday", time_expression="evening", players=10, language="en", intent="check_availability")])
    response = service.handle("en-1", "Any football pitch free Friday evening near Malki for 10 people?")
    assert response.status == "available_options"
    assert response.request.start_time is None
    assert service.repo.bookings("malki-football-01", "2026-11-27") == []


def test_vague_query_asks_sport_first(make_service):
    response = make_service([extracted(date_expression="اليوم", intent="check_availability")]).handle("vague", "في شي ملعب فاضي اليوم؟")
    assert response.status == "needs_clarification"
    assert response.details["missing_field"] == "sport"


def test_conflict_offers_and_accepts_specific_alternative(make_service):
    service = make_service([
        extracted(sport="بدمينتون", area="كفرسوسة", date_expression="السبت", time_expression="الساعة 6 المسا", duration_minutes=90, players=4),
        extracted(intent="accept_offer", selected_option="الأول"),
    ])
    offered = service.handle("alt", "بدي بدمينتون بكفرسوسة السبت عالستة لمدة ساعة ونص لأربعة")
    assert offered.status == "alternatives"
    assert offered.details["options"][0]["start_time"] == "19:30"
    accepted = service.handle("alt", "إي احجز الأول")
    assert accepted.status == "confirmed"


def test_two_options_plain_yes_needs_selection(make_service):
    service = make_service([
        extracted(sport="football", date_expression="Friday", time_expression="evening", players=10, language="en", intent="check_availability"),
        extracted(language="en", intent="accept_offer"),
    ])
    assert service.handle("two", "Any football Friday evening for 10?").status == "available_options"
    response = service.handle("two", "Yes")
    assert response.status == "needs_clarification"
    assert response.details["missing_field"] == "selected_option"


def test_decline_closes_offer(make_service):
    service = make_service([
        extracted(sport="football", area="Malki", date_expression="Friday", time_expression="evening", players=10, language="en", intent="check_availability"),
        extracted(language="en", intent="decline_offer"),
    ])
    service.handle("decline", "Any football Friday evening near Malki for 10?")
    assert service.handle("decline", "No thanks").status == "declined"
    assert service.repo.get_pending("decline") is None


def test_midnight_keeps_resolved_date(make_service):
    times = iter([datetime(2026, 11, 26, 23, 59, tzinfo=TZ), datetime(2026, 11, 27, 0, 1, tzinfo=TZ)])
    service = make_service([extracted(sport="بادل", area="المزة", date_expression="بكرا", time_expression="7 المسا", players=4), extracted(duration_minutes=90, intent="provide_details")])
    service.clock = lambda: next(times)
    service.handle("midnight", "بادل بكرا 7 المسا بالمزة لأربعة")
    response = service.handle("midnight", "ساعة ونص")
    assert response.request.date == "2026-11-27"


def test_adjacent_bookings_allowed(make_service):
    service = make_service([])
    first = {"venue_id":"malki-tennis-01","date":"2026-11-26","start_time":"15:00","end_time":"16:00"}
    second = {"venue_id":"malki-tennis-01","date":"2026-11-26","start_time":"16:00","end_time":"17:00"}
    assert service.repo.create_booking("a", first, 2)[0]
    assert service.repo.create_booking("b", second, 2)[0]


def test_date_and_time_parsing_edges():
    today = datetime(2026, 11, 26).date()
    assert resolve_date("بعد بكرا", today).isoformat() == "2026-11-28"
    assert parse_time("سبعة ونص المسا")[0] == "19:30"
    assert parse_time("Friday evening")[0] is None


def test_am_pm_and_arabic_meridiem_are_converted_to_24_hour_time():
    assert parse_time("الساعة 9 الصبح")[0] == "09:00"
    assert parse_time("الساعة 7 المسا")[0] == "19:00"
    assert parse_time("7 PM")[0] == "19:00"
    assert parse_time("7 pm")[0] == "19:00"
    assert parse_time("12 AM")[0] == "00:00"
    assert parse_time("12 PM")[0] == "12:00"

    flexible, evening_window = parse_time("Friday evening")
    constrained, after_window = parse_time("بعد الستة المسا")
    assert flexible is None
    assert evening_window == {"window_start": "17:00", "window_end": "22:30"}
    assert constrained is None
    assert after_window == {"window_start": "18:01", "window_end": "22:30"}


def test_attached_english_am_pm_preserves_minutes():
    assert parse_time("7pm")[0] == "19:00"
    assert parse_time("7PM")[0] == "19:00"
    assert parse_time("7 PM")[0] == "19:00"
    assert parse_time("7:30pm")[0] == "19:30"
    assert parse_time("9am")[0] == "09:00"
    assert parse_time("12am")[0] == "00:00"
    assert parse_time("12pm")[0] == "12:00"


def test_accepting_general_availability_waits_for_booking_details(make_service):
    service = make_service([
        extracted(sport="football", area="Malki", date_expression="Friday", time_expression="evening", players=10, language="ar", intent="check_availability"),
        extracted(language="ar", intent="accept_offer"),
        extracted(time_expression="من الساعة 6 المسا", duration_minutes=60, language="ar", intent="provide_details"),
    ])

    offered = service.handle("availability-to-booking", "في ملعب كرة قدم فاضي الجمعة المسا بالمالكي لعشرة أشخاص؟")
    assert offered.status == "available_options"
    assert offered.details["options"][0]["start_time"] == "17:00"
    assert offered.details["options"][0]["end_time"] == "22:00"

    accepted = service.handle("availability-to-booking", "إي احجز")
    assert accepted.status == "needs_clarification"
    assert accepted.details["missing_field"] == "start_time"
    assert service.repo.bookings("malki-football-01", "2026-11-27") == []

    confirmed = service.handle("availability-to-booking", "من الساعة 6 المسا لمدة ساعة")
    assert confirmed.status == "confirmed"
    bookings = service.repo.bookings("malki-football-01", "2026-11-27")
    assert len(bookings) == 1
    assert bookings[0]["start_time"] == "18:00"
    assert bookings[0]["end_time"] == "19:00"


def test_accepting_general_availability_with_details_books_only_requested_slot(make_service):
    service = make_service([
        extracted(sport="football", area="Malki", date_expression="Friday", time_expression="evening", players=10, language="ar", intent="check_availability"),
        extracted(time_expression="الساعة 6 المسا", duration_minutes=60, language="ar", intent="accept_offer"),
    ])

    service.handle("accept-with-details", "في ملعب كرة قدم فاضي الجمعة المسا بالمالكي لعشرة أشخاص؟")
    response = service.handle("accept-with-details", "إي احجز من الساعة 6 المسا لمدة ساعة")

    assert response.status == "confirmed"
    bookings = service.repo.bookings("malki-football-01", "2026-11-27")
    assert len(bookings) == 1
    assert bookings[0]["start_time"] == "18:00"
    assert bookings[0]["end_time"] == "19:00"


def test_closest_alternative_uses_latest_valid_start_in_free_interval(make_service):
    """Saturday padel is 09:00-13:00; closest 90m slot to 19:00 is 11:30."""
    service = make_service([
        extracted(
            sport="بادل",
            area="المزة",
            date_expression="السبت",
            time_expression="الساعة 7 المسا",
            duration_minutes=90,
            players=4,
        )
    ])

    response = service.handle(
        "closest-alternative",
        "بدي احجز بادل السبت الساعة 7 المسا بالمزة لمدة ساعة ونص، نحنا 4",
    )

    assert response.status == "alternatives"
    assert response.details["options"][0]["venue_id"] == "mezzeh-padel-01"
    assert response.details["options"][0]["start_time"] == "11:30"
    assert response.details["options"][0]["end_time"] == "13:00"


def test_exact_booking_does_not_confirm_a_different_requested_area(make_service):
    service = make_service([
        extracted(
            sport="بادل",
            area="أبو رمانة",
            date_expression="الأحد",
            time_expression="الساعة 7 المسا",
            duration_minutes=90,
            players=4,
        )
    ])
    occupied = {
        "venue_id": "abou-padel-02",
        "date": "2026-11-29",
        "start_time": "19:00",
        "end_time": "20:30",
    }
    assert service.repo.create_booking("existing", occupied, 4)[0]

    response = service.handle(
        "area-conflict",
        "بدنا نحجز بادل الأحد الساعة 7 المسا بأبو رمانة لمدة ساعة ونص، نحنا 4",
    )

    assert response.status == "alternatives"
    assert response.details["options"][0]["area"] == "أبو رمانة"
    assert response.details["options"][0]["start_time"] == "20:30"
    assert service.repo.bookings("mezzeh-padel-01", "2026-11-29") == []


def test_area_specific_inquiry_does_not_return_another_area(make_service):
    service = make_service([
        extracted(
            sport="football",
            area="Malki",
            date_expression="Friday",
            time_expression="evening",
            players=10,
            language="en",
            intent="check_availability",
        )
    ])

    response = service.handle(
        "malki-only",
        "Any football pitch free Friday evening near Malki for 10 people?",
    )

    assert response.status == "available_options"
    assert response.details["options"]
    assert all(option["area"] == "Malki" for option in response.details["options"])


def test_current_day_inquiry_keeps_remaining_part_of_an_open_interval(make_service):
    now = datetime(2026, 11, 27, 18, 15, tzinfo=TZ)
    service = make_service([
        extracted(
            sport="football",
            area="Malki",
            date_expression="Friday",
            time_expression="evening",
            players=10,
            language="en",
            intent="check_availability",
        )
    ], now=now)

    response = service.handle(
        "malki-open-now",
        "Any football pitch free Friday evening near Malki for 10 people?",
    )

    assert response.status == "available_options"
    assert response.details["options"][0]["area"] == "Malki"
    assert response.details["options"][0]["start_time"] == "18:15"
    assert response.details["options"][0]["end_time"] == "22:00"


def test_endpoint_with_fake_model(client_for):
    client = client_for([extracted(date_expression="اليوم", intent="check_availability")])
    response = client.post("/api/booking-assistant", json={"conversation_id":"postman-demo","message":"في شي ملعب فاضي اليوم؟"})
    assert response.status_code == 200
    assert response.json()["status"] == "needs_clarification"
