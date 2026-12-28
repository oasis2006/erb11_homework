import csv
import logging
import os
import re
from datetime import datetime, timezone

import psycopg2
from psycopg2 import OperationalError, DatabaseError

# ================= 設定區 =================
DB_CONFIG = {
    "dbname":   os.getenv("DB_NAME",     "erb11"),
    "user":     os.getenv("DB_USER",     "dw"),
    "password": os.getenv("DB_PASSWORD", "M@rsha11"),
    "host":     os.getenv("DB_HOST",     "localhost"),
    "port":     os.getenv("DB_PORT",     "5432"),
}
EXPORT_DIR = "output"

EMAIL_REGEX = re.compile(r"^[\w\.\-]+@[\w\.\-]+\.\w+$")
PHONE_REGEX = re.compile(r"^\+?[0-9]{7,15}$")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


# ================= 1. 模擬原始髒資料 =================
def generate_raw_data():
    raw_menus = [
        "  Grilled Salmon  ",
        "wagyu steak",
        "TRUFFLE RISOTTO",
        "Margherita Pizza",
        "Pad Thai",
        "Sushi Platter",
        "Beef Wellington",
        "Lobster Bisque",
        "Caesar Salad",
        "Duck Confit",
        "Ramen",
        "Paella",
        "Tiramisu",
        "Croissant",
        "Fish and Chips",
        "Chicken Tikka Masala",
        "Tacos al Pastor",
        "Pho",
        "Greek Salad",
        "BBQ Ribs",
        "Grilled Salmon",       # duplicate
        "",                     # empty
        "   ",                  # empty
        "Chocolate Lava Cake",
    ]

    raw_chefs = [
        (" Gordon Ramsay ", "gordon.jpg", "Michelin-starred chef.", " +85291234567 ", "gordon@kitchen.com", "true", "2010-05-01"),
        ("Massimo Bottura", "massimo.jpg", "Italian maestro.", "390591234567", "massimo@osteria.com", "True", "2005-03-15"),
        ("Thomas Keller", "keller.jpg", "French Laundry founder.", "12125550199", "tk@frenchlaundry.com", "1", "2000-01-20"),
        ("Heston Blumenthal", "heston.jpg", "Molecular gastronomy.", "+441344123456", "heston@fatduck.com", "yes", "1995-08-10"),
        ("Alice Waters", "alice.jpg", "Chez Panisse founder.", "15105550188", "alice@chezpanisse.com", "TRUE", "1971-08-28"),
        ("Ferran Adria", "ferran.jpg", "El Bulli legend.", "34972123456", "ferran@elbulli.com", "true", "1984-01-01"),
        ("Nobu Matsuhisa", "nobu.jpg", "Japanese fusion pioneer.", "13105550177", "nobu@noburestaurants.com", "false", "1987-06-12"),
        ("Wolfgang Puck", "wolfgang.jpg", "Spago founder.", "13105550166", "wolf@puck.com", "False", "1982-03-01"),
        ("Daniel Boulud", "daniel.jpg", "Daniel NYC.", "12125550155", "daniel@danielnyc.com", "true", "1993-05-19"),
        ("Dominique Crenn", "crenn.jpg", "Atelier Crenn.", "14155550144", "crenn@ateliercrenn.com", "True", "2011-11-11"),
        ("Jose Andres", "andres.jpg", "ThinkFoodGroup.", "12025550133", "jose@thinkfood.com", "1", "1993-07-07"),
        ("Yotam Ottolenghi", "yotam.jpg", "London restaurateur.", "442071234567", "yotam@ottolenghi.com", "yes", "2002-04-22"),
        ("Rene Redzepi", "rene.jpg", "Noma founder.", "4532123456", "rene@noma.dk", "TRUE", "2003-11-01"),
        ("David Chang", "david.jpg", "Momofuku.", "12125550122", "david@momofuku.com", "true", "2004-08-18"),
        ("Anne-Sophie Pic", "pic.jpg", "Maison Pic.", "33475123456", "pic@maisonpic.com", "false", "1997-03-09"),
        ("Clare Smyth", "clare.jpg", "Core by Clare Smyth.", "442071111111", "clare@core.com", "False", "2002-02-02"),
        ("Paul Bocuse", "bocuse.jpg", "French legend.", "33472123456", "paul@bocuse.fr", "true", "1959-01-01"),
        ("Joel Robuchon", "joel.jpg", "Atelier de Joel.", "33144123456", "joel@robuchon.com", "True", "1976-06-15"),
        ("Marcus Wareing", "marcus.jpg", "Marcus.", "442071222222", "marcus@wareing.com", "1", "1987-09-01"),
        ("Atul Kochhar", "atul.jpg", "Benares.", "442071333333", "atul@benares.com", "yes", "1994-05-10"),
        # invalid data
        ("", "empty.jpg", "No name", "442071444444", "noname@chef.com", "true", "2020-01-01"),
        ("Bad Email Chef", "bad.jpg", "Invalid email", "442071555555", "not-an-email", "true", "2021-01-01"),
        ("Bad Phone Chef", "bad2.jpg", "Invalid phone", "abc", "badphone@chef.com", "false", "2021-01-02"),
        ("Bad Date Chef", "bad3.jpg", "Invalid date", "442071666666", "baddate@chef.com", "false", "not-a-date"),
        ("Bad Bool Chef", "bad4.jpg", "Invalid bool", "442071777777", "badbool@chef.com", "maybe", "2021-01-04"),
        ("Gordon Ramsay", "gordon2.jpg", "Duplicate email", "+85291234567", "gordon@kitchen.com", "true", "2010-05-01"),
    ]

    raw_contacts = []
    listings = ["chef", "menu", "restaurant"]
    for i in range(26):
        raw_contacts.append((
            listings[i % 3],
            (i % 20) + 1,
            f"  Customer {i+1}  ",
            f"customer{i+1}@example.com" if i % 7 != 0 else "bad-email",
            f"  Message from customer {i+1}.  ",
            f"  Address {i+1}, Hong Kong  " if i % 4 != 0 else "",
            f"+8529000{i+1:04d}" if i % 6 != 0 else "invalid-phone",
            f"2024-{(i % 12) + 1:02d}-{(i % 28) + 1:02d} 10:30:00" if i % 9 != 0 else "bad-date",
            (i % 5) + 1 if i % 8 != 0 else -1,
        ))
    return raw_menus, raw_chefs, raw_contacts


# ================= 2. cleanup and format=================
def clean_menus(raw_menus):
    cleaned = []
    seen = set()
    errors = 0

    for food in raw_menus:
        c_food = str(food).strip().title()
        if not c_food:
            errors += 1
            continue
        if c_food in seen:
            errors += 1
            continue
        seen.add(c_food)
        cleaned.append((c_food,))

    i = 1
    while len(cleaned) < 20:
        candidate = f"Chef Special Menu {i:02d}"
        if candidate not in seen:
            seen.add(candidate)
            cleaned.append((candidate,))
        i += 1

    logger.info(f"cleanup Menu ok: {len(cleaned)} row, removed: {errors} row")
    return cleaned


def _parse_bool(val):
    if isinstance(val, bool):
        return val
    s = str(val).strip().lower()
    if s in ("true", "1", "yes", "y", "t"):
        return True
    if s in ("false", "0", "no", "n", "f"):
        return False
    return None


def _parse_datetime(val):
    s = str(val).strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%d %H:%M:%S", "%d-%m-%Y", "%Y-%m-%d %H:%M"):
        try:
            dt = datetime.strptime(s, fmt)
            return dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def clean_chefs(raw_chefs):
    cleaned = []
    seen_emails = set()
    errors = 0

    for (name, portrait, bio, phone, email, is_mvp, hire_date) in raw_chefs:
        c_name = str(name).strip().title()
        c_portrait = str(portrait).strip()
        c_bio = str(bio).strip()
        c_phone = re.sub(r"\s+", "", str(phone).strip())
        c_email = str(email).strip().lower()
        c_mvp = _parse_bool(is_mvp)
        c_hire = _parse_datetime(hire_date)

        if not c_name or not c_portrait or not c_bio:
            errors += 1
            continue
        if not EMAIL_REGEX.match(c_email):
            errors += 1
            continue
        if not PHONE_REGEX.match(c_phone):
            errors += 1
            continue
        if c_mvp is None or c_hire is None:
            errors += 1
            continue
        if c_email in seen_emails:
            errors += 1
            continue

        seen_emails.add(c_email)
        cleaned.append((
            c_name, c_portrait, c_bio, c_phone, c_email, c_mvp, c_hire
        ))

    i = 1
    while len(cleaned) < 20:
        email = f"autochef{i:02d}@example.com"
        if email not in seen_emails:
            seen_emails.add(email)
            cleaned.append((
                f"Auto Chef {i}", f"auto_chef_{i}.jpg",
                "Automatically generated chef profile.",
                f"+8529100{i:04d}", email, False,
                datetime(2020, 1, 1, tzinfo=timezone.utc)
            ))
        i += 1

    logger.info(f"cleanup Chef ok: {len(cleaned)} row, removed: {errors} row")
    return cleaned


def clean_contacts(raw_contacts):
    cleaned = []
    errors = 0

    for (listing, listing_id, name, email, message, address, phone, c_date, user_id) in raw_contacts:
        c_listing = str(listing).strip().lower()
        c_name = str(name).strip().title()
        c_message = str(message).strip()
        c_phone = re.sub(r"\s+", "", str(phone).strip())

        c_email = str(email).strip().lower() if email and str(email).strip() else None
        if c_email and not EMAIL_REGEX.match(c_email):
            errors += 1
            logger.warning(f"removed contact with invalid Email: {c_email}")
            continue

        c_address = str(address).strip() if address and str(address).strip() else None
        c_dt = _parse_datetime(c_date)

        if not c_listing or not c_name or not c_message:
            errors += 1
            continue
        if not PHONE_REGEX.match(c_phone):
            errors += 1
            continue
        if c_dt is None:
            errors += 1
            continue
        try:
            c_listing_id = int(listing_id)
            if c_listing_id <= 0:
                raise ValueError
        except (TypeError, ValueError):
            errors += 1
            continue

        c_user_id = None
        if user_id is not None:
            try:
                uid = int(user_id)
                c_user_id = uid if uid > 0 else None
            except (TypeError, ValueError):
                c_user_id = None

        cleaned.append((
            c_listing, c_listing_id, c_name, c_email, c_message,
            c_address, c_phone, c_dt, c_user_id
        ))

    i = 1
    while len(cleaned) < 20:
        cleaned.append((
            "chef", i, f"Auto Customer {i}", f"auto{i:02d}@example.com",
            f"Auto-generated message {i}.", f"Auto Address {i}",
            f"+8529200{i:04d}", datetime(2024, 1, 1, 10, 0, tzinfo=timezone.utc),
            i
        ))
        i += 1

    logger.info(f"cleanup Contact ok: {len(cleaned)} row, removed: {errors} row")
    return cleaned


# ================= 3. 資料庫操作 =================
def get_connection():
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        logger.info("connection success PostgreSQL database (erb11)")
        return conn
    except OperationalError as e:
        logger.error(f"database connect failed: {e}")
        raise


def import_data(conn, menus, chefs, contacts):
    try:
        with conn.cursor() as cur:
            # 1. listings_menu
            menu_map = {}
            for (food,) in menus:
                cur.execute("SELECT id FROM public.listings_menu WHERE food = %s LIMIT 1;", (food,))
                row = cur.fetchone()
                if row:
                    menu_map[food] = row[0]
                else:
                    cur.execute(
                        "INSERT INTO public.listings_menu (food) VALUES (%s) RETURNING id;",
                        (food,)
                    )
                    menu_map[food] = cur.fetchone()[0]
            logger.info(f"import listings_menu done: {len(menu_map)} row")

            # 2. chefs_chef
            chef_map = {}
            for (name, portrait, bio, phone, email, is_mvp, hire_date) in chefs:
                cur.execute("SELECT id FROM public.chefs_chef WHERE email = %s LIMIT 1;", (email,))
                existing = cur.fetchone()
                if existing:
                    cur.execute("""
                        UPDATE public.chefs_chef
                        SET name=%s, portrait=%s, bio=%s, phone=%s, is_mvp=%s, hire_date=%s
                        WHERE id=%s;
                    """, (name, portrait, bio, phone, is_mvp, hire_date, existing[0]))
                    chef_map[email] = existing[0]
                else:
                    cur.execute("""
                        INSERT INTO public.chefs_chef
                        (name, portrait, bio, phone, email, is_mvp, hire_date)
                        VALUES (%s,%s,%s,%s,%s,%s,%s)
                        RETURNING id;
                    """, (name, portrait, bio, phone, email, is_mvp, hire_date))
                    chef_map[email] = cur.fetchone()[0]
            logger.info(f"import chefs_chef done: {len(chef_map)} row")

            # 3. contacts_contact
            inserted_contacts = 0
            for row in contacts:
                (listing, listing_id, name, email, message,
                 address, phone, contact_date, user_id) = row

                cur.execute("""
                    SELECT id FROM public.contacts_contact
                    WHERE name = %s AND phone = %s AND contact_date = %s
                    LIMIT 1;
                """, (name, phone, contact_date))
                if cur.fetchone():
                    continue

                cur.execute("""
                    INSERT INTO public.contacts_contact
                    (listing, listing_id, name, email, message, address,
                     phone, contact_date, user_id)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s);
                """, (listing, listing_id, name, email, message,
                      address, phone, contact_date, user_id))
                inserted_contacts += 1

            logger.info(f"import contacts_contact done: {inserted_contacts} row（duplicates skipped）")

        conn.commit()
        logger.info("Committed (Commit)")
    except DatabaseError as e:
        conn.rollback()
        logger.error(f"import failed (Rollback): {e}")
        raise


def export_data_to_csv(conn):
    os.makedirs(EXPORT_DIR, exist_ok=True)
    export_sql = {
        "listings_menu": "SELECT id, food FROM public.listings_menu ORDER BY id;",
        "chefs_chef": (
            "SELECT id, name, portrait, bio, phone, email, is_mvp, hire_date "
            "FROM public.chefs_chef ORDER BY id;"
        ),
        "contacts_contact": (
            "SELECT id, listing, listing_id, name, email, message, address, "
            "phone, contact_date, user_id FROM public.contacts_contact ORDER BY id;"
        ),
    }

    try:
        with conn.cursor() as cur:
            for table_name, sql in export_sql.items():
                cur.execute(sql)
                cols = [desc[0] for desc in cur.description]
                rows = cur.fetchall()

                csv_path = os.path.join(EXPORT_DIR, f"{table_name}.csv")
                with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
                    writer = csv.writer(f)
                    writer.writerow(cols)
                    writer.writerows(rows)

                logger.info(f"[export CSV] {table_name}: {len(rows)} row -> {csv_path}")
    except DatabaseError as e:
        logger.error(f"CSV export failed: {e}")
        raise


# ================= 主程式 =================
def main():
    logger.info("========== started erb11 ETL (psycopg2) ==========")
    raw_menus, raw_chefs, raw_contacts = generate_raw_data()

    clean_menus_list = clean_menus(raw_menus)
    clean_chefs_list = clean_chefs(raw_chefs)
    clean_contacts_list = clean_contacts(raw_contacts)

    conn = None
    try:
        conn = get_connection()
        import_data(conn, clean_menus_list, clean_chefs_list, clean_contacts_list)
        export_data_to_csv(conn)
    except Exception as e:
        logger.critical(f"execution failed: {e}")
    finally:
        if conn:
            conn.close()
            logger.info("database closed")
    logger.info("========== End ==========")


if __name__ == "__main__":
    main()