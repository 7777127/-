import asyncio
import json
from datetime import datetime, timezone, timedelta

from curl_cffi.requests import AsyncSession
from dtek_client import DtekClient
from dtek_client.browser_auth import get_cleared_cookies
from dtek_client.exceptions import DtekBlockedError

SITE_KEY = "kem"

CITY = "м. Київ"
STREET = "вул. Бальзака Оноре"
HOUSE = "63/Б"

BASE_URL = "https://www.dtek-kem.com.ua"
SCHEDULE_URL = f"{BASE_URL}/ua/shutdowns"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)


async def fetch_response_with_browser() -> object:
    cookies, csrf_token = await get_cleared_cookies(
        SCHEDULE_URL,
        user_agent=USER_AGENT,
    )

    session = AsyncSession(
        timeout=30.0,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "Accept-Language": "uk,en-US;q=0.9,en;q=0.8",
        },
        cookies=cookies,
        impersonate="chrome120",
    )

    try:
        async with DtekClient(
            SITE_KEY,
            ajax_url=f"{BASE_URL}/ua/ajax",
            session=session,
            csrf_token=csrf_token,
            user_agent=USER_AGENT,
        ) as client:
            return await client.get_home_num(CITY, STREET)
    finally:
        await session.close()


async def main() -> None:
    try:
        async with DtekClient(SITE_KEY) as client:
            response = await client.get_home_num(CITY, STREET)
    except DtekBlockedError:
        print("DTEK WAF challenge detected. Retrying through headless Chromium...")
        response = await fetch_response_with_browser()

    house = response.find_house(HOUSE)

    if house is None:
        raise RuntimeError(
            f"Будинок {HOUSE!r} не знайдено на {STREET!r}. "
            f"Приклади доступних будинків: {list(response.houses)[:20]}"
        )

    group_id = house.primary_group

    if not group_id:
        raise RuntimeError(
            f"DTEK не повернув групу для будинку {HOUSE!r}."
        )

    group_name = ""

    if response.preset:
        group_name = str(
            response.preset.sch_names.get(group_id, "")
        )

    today = None
    tomorrow = None

    if response.fact:
        today = response.fact.get_group_today(group_id)

        tomorrow_date = (
            response.fact.today_date + timedelta(days=1)
        )

        tomorrow = response.fact.get_group_for_date(
            tomorrow_date,
            group_id,
        )

    group = f"{CITY}, {STREET}, {HOUSE}"

    result = {
        "ok": True,
        "site": SITE_KEY,
        "address": {
            "city": CITY,
            "street": STREET,
            "house": HOUSE,
        },
        "fetchedAt": datetime.now(timezone.utc).isoformat(),
        "group": group,
        "today": today,
        "tomorrow": tomorrow,
    }

    with open(
        "dtek-data.json",
        "w",
        encoding="utf-8",
    ) as f:
        json.dump(
            result,
            f,
            ensure_ascii=False,
            indent=2,
            default=str,
        )

    print(
        json.dumps(
            result,
            ensure_ascii=False,
            indent=2,
            default=str,
        )
    )


if __name__ == "__main__":
    asyncio.run(main())
