# FitCircle Booking Assistant

## Overview

FitCircle accepts one natural-language customer message in Levantine Arabic, English, or a mix of both per HTTP request, with a `conversation_id` that links follow-up messages. It returns the effective booking request, the decision made by Python, relevant booking or availability details, and a customer-ready reply.

## How to run

### Requirements

- Python 3.12+
- A Groq API key for live requests
- Windows PowerShell commands are shown below

Create and activate a virtual environment, then install the dependencies:

Open PowerShell in the project root.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Create the environment file:

```powershell
Copy-Item .env.example .env
```

Set the following values in `.env`:

```dotenv
GROQ_API_KEY=your_real_key_here
GROQ_MODEL=openai/gpt-oss-120b
DATABASE_PATH=fitcircle.db
```

Do not send `GROQ_API_KEY` in the HTTP body or commit `.env`. Start FastAPI from the project root:

```powershell
python -m uvicorn fitcircle.main:app --reload
```

The API documentation is available at `http://127.0.0.1:8000/docs`, and the health endpoint is `http://127.0.0.1:8000/health`.

The first request to `/api/booking-assistant` creates the SQLite database and its tables automatically.

### Postman example

Send `POST http://127.0.0.1:8000/api/booking-assistant` with `Content-Type: application/json`:

```json
{
  "conversation_id": "postman-example-01",
  "message": "بدي احجز ملعب بادل بكرا الساعة 7 المسا بالمزة، نحنا 4"
}
```

To continue the conversation, send another request with exactly the same `conversation_id`:

```json
{
  "conversation_id": "postman-example-01",
  "message": "ساعة ونص"
}
```

The pending record retains the previously resolved date and known fields, so a follow-up does not reinterpret the original relative date.

### Automated tests

The automated tests use a mock model client and run without a Groq API key.

```powershell
python -m pytest -q
```

The latest local automated run completed with `15 passed`.

## Design choices

The service uses two Groq calls. The first extracts booking fields and intent; Python then resolves dates in the `Asia/Damascus` time zone, checks availability, and makes the booking decision. The second call phrases the already-decided result as a customer-ready reply.

`venues.json` contains the fixed mock venue catalogue and weekly availability. SQLite stores mutable data, including confirmed bookings, pending requests, conversation context, and offered options.

An availability inquiry shows options without creating a booking. When the customer accepts an offered option, the service checks availability again before confirming it. The service respects the requested area when confirming a booking. It can offer another area as an explicit alternative.

## Known limits

- The search window covers today and the following six days in the `Asia/Damascus` time zone.
- Alternatives are searched within the requested day.
- The date and time parser supports a defined set of common Arabic and English expressions rather than unrestricted natural-language dates.

## Test results

The ten messages below were tested in Postman on November 27, 2026 (Damascus time). T04 and T05 continue T01, while T09 continues T03.

| ID | Customer message | Actual outcome | Actual reply |
|---|---|---|---|
| T01 | بدي احجز ملعب بادل بكرا الساعة 7 المسا بالمزة، نحنا 4 | `needs_clarification` — extracted the Saturday 19:00 request and asked for the missing duration. | قديش بدكن مدة اللعب؟ |
| T02 | Any football pitch free Friday evening near Malki for 10 people? | `available_options` — detected `language=en` and `time_expression="evening"`, then offered Malki Football Pitch from 18:01–22:00 without booking. | We have a free football pitch at Malki on Friday from 6:01 PM to 10 PM. Does that work for your group of 10? |
| T03 | في شي ملعب فاضي اليوم؟ | `needs_clarification` — retained 2026-11-27 as “today” and asked for the sport. | أي رياضة بتحبوا تلعبوا اليوم؟ |
| T04 | ساعة ونص | `alternatives` — interpreted the follow-up as 90 minutes and offered 11:30–13:00 in Mezzeh. | الساعة سبعة المسا محجوزة، بس في موعد بملعب المزة للبادل من الـ11 ونص للواحدة الظهر. بيناسبكن؟ |
| T05 | إي احجز الخيار الأول | `confirmed` — booked the stored Mezzeh option on 2026-11-28 from 11:30–13:00. | حجزنالك ملعب المزة للبادل يوم 28 نوفمبر من الـ11 ونص للـ1 الظهر. إذا في شي تاني، خبرنا! |
| T06 | بدي احجز بادل الأحد الساعة 7 المسا بأبو رمانة لمدة ساعة ونص، نحنا 4 | `confirmed` — booked Abou Rummaneh Padel on 2026-11-29 from 19:00–20:30. | حجزنالك ملعب أبو رمانة للبادل يوم الأحد من السابعة للثامنة والنص. بنستناكم! |
| T07 | بدنا نحجز بادل الأحد الساعة 7 المسا بأبو رمانة لمدة ساعة ونص، نحنا 4 | `alternatives` — offered Abou Rummaneh 20:30–22:00 first and Mezzeh 19:00–20:30 second. | الله يعافيك! الساعة 7 المسا بأبو رمانة محجوز، بس في خيار بملعب أبو رمانة للبادل من التمانة ونص للـ10 المسا، أو بملعب المزة للبادل من السبعة للمسا للـ8 ونص. أي واحد بتفضّل؟ |
| T08 | مرحبا، Any padel court free Sunday evening in Abou Rummaneh for 4 players? | `available_options` — detected `language=mixed` and offered Abou Rummaneh 18:00–19:00 and 20:30–22:30 without booking. | أهلين! عندنا ملعب أبو رمانة للبادل متاح الأحد بالمسا: من ٦:٠٠ لحتى ٧:٠٠ أو من ٨:٣٠ لحتى ١٠:٣٠ المسا. أي وحدة بتفضل؟ |
| T09 | كرة قدم | `available_options` — retained the T03 date and inquiry intent, then offered Mezzeh Football 19:00–23:00. | فيه إتاحة اليوم بمسا على ملعب المزة لكرة القدم من السابعة للمسا لحد 11 بالليل. بيناسبكم؟ |
| T10 | بدي احجز تنس الثلاثاء الساعة 11 بالليل بالمزة لمدة ساعتين، نحنا شخصين | `unavailable` — found no matching option for Tuesday at 23:00 in Mezzeh. | المزة يوم الثلاثاء الساعة 11 بالليل غير متاح للساعةين، فيكم تختاروا يوم تاني يناسبكم؟ |

## AI tools used

I used Codex to build the FastAPI service and write tests. I tried Qwen before choosing `openai/gpt-oss-120b` on Groq because its replies sounded more natural in the Syrian Arabic examples I tested. I refined the extraction and reply prompts separately, testing details such as sport and area names, greetings, and 12-hour time formatting.

During manual testing, I noticed that the service suggested 09:00 for a 19:00 request, even though an 11:30 start would fit the full 90 minutes before the court closed at 13:00. I used Codex to add a test for that case and verified that the corrected code returned 11:30 with the same venue data.