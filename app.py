"""
Khana Tracker - a simple calorie tracker for Pakistani meals.
Run locally:  streamlit run app.py
"""

import json
import re
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

# ---------------------------------------------------------------
# Settings
# ---------------------------------------------------------------
APP_TZ = ZoneInfo("Asia/Karachi")      # so "today" is Pakistan's today
DATA_DIR = Path("data")                # one JSON file per user lives here
GROQ_MODEL = "openai/gpt-oss-20b"      # free Groq model (change here if needed)
MEALS = ["Breakfast", "Lunch", "Dinner", "Snacks"]

# Mifflin-St Jeor activity factors
ACTIVITY = {
    "Sedentary (little or no exercise)": 1.2,
    "Lightly active (light exercise 1-3 days/week)": 1.375,
    "Moderately active (exercise 3-5 days/week)": 1.55,
    "Very active (hard exercise 6-7 days/week)": 1.725,
    "Extra active (physical job + daily training)": 1.9,
}

# Gradual changes only: about 0.5 kg/week loss, about 0.25 kg/week gain
GOALS = {"Maintain weight": 0, "Gradual loss": -500, "Gradual gain": 300}

# Safe minimum daily intake for adults (a common clinical guideline)
SAFE_MIN = {"Male": 1500, "Female": 1200}

# ---------------------------------------------------------------
# Food database: name -> (portion, grams, kcal, protein, carbs, fat)
# Values are typical home-cooked averages; real recipes vary.
# ---------------------------------------------------------------
FOODS = {
    # Breads
    "Roti / Chapati": ("1 medium roti", 40, 120, 4, 24, 1.5),
    "Paratha (plain)": ("1 medium paratha", 80, 260, 5, 32, 13),
    "Aloo paratha": ("1 medium paratha", 120, 300, 6, 40, 13),
    "Naan": ("1 medium naan", 90, 260, 8, 45, 5),
    "Puri": ("1 puri", 30, 100, 2, 12, 5),
    "Bread (white)": ("1 slice", 28, 75, 2.5, 14, 1),
    "Rusk": ("2 pieces", 30, 130, 3, 22, 3.5),
    # Rice
    "Plain boiled rice": ("1 cup cooked", 160, 205, 4, 45, 0.5),
    "Daal chawal": ("1 plate", 350, 450, 15, 75, 10),
    "Chicken biryani": ("1 plate", 300, 500, 22, 60, 19),
    "Beef biryani": ("1 plate", 300, 540, 24, 60, 22),
    "Chicken pulao": ("1 plate", 300, 450, 20, 58, 15),
    # Daal & vegetables
    "Daal (masoor / moong)": ("1 bowl", 200, 200, 10, 25, 7),
    "Chana daal": ("1 bowl", 200, 240, 12, 30, 8),
    "Cholay (chana masala)": ("1 bowl", 200, 280, 11, 35, 10),
    "Aloo matar": ("1 bowl", 200, 200, 5, 25, 9),
    "Mixed sabzi": ("1 bowl", 200, 160, 4, 16, 9),
    "Bhindi masala": ("1 bowl", 150, 150, 3, 12, 10),
    "Saag": ("1 bowl", 200, 180, 6, 12, 12),
    "Kachumber salad": ("1 bowl", 150, 35, 1.5, 7, 0.3),
    # Meat dishes
    "Chicken salan": ("1 bowl", 200, 300, 24, 8, 19),
    "Chicken karahi": ("1 bowl", 200, 380, 26, 6, 28),
    "Mutton karahi": ("1 bowl", 200, 450, 26, 6, 36),
    "Beef qorma": ("1 bowl", 200, 420, 24, 8, 32),
    "Nihari": ("1 bowl", 250, 450, 28, 10, 33),
    "Haleem": ("1 bowl", 250, 380, 22, 35, 17),
    "Aloo gosht": ("1 bowl", 250, 350, 20, 18, 22),
    "Keema": ("1 bowl", 200, 400, 26, 8, 29),
    "Seekh kabab": ("1 kabab", 50, 130, 9, 2, 10),
    "Shami kabab": ("1 kabab", 50, 120, 7, 6, 8),
    "Chapli kabab": ("1 kabab", 100, 300, 16, 8, 23),
    "Chicken tikka": ("1 leg piece", 150, 250, 32, 3, 12),
    "Fried fish": ("1 piece", 100, 230, 20, 8, 13),
    "Chicken shawarma": ("1 roll", 250, 500, 28, 45, 22),
    # Eggs & dairy
    "Boiled egg": ("1 large egg", 50, 75, 6.3, 0.6, 5.3),
    "Fried egg (anda fry)": ("1 egg", 46, 90, 6, 0.5, 7),
    "Omelette (2 eggs)": ("1 omelette", 120, 200, 13, 3, 15),
    "Dahi (plain yogurt)": ("1 cup", 245, 150, 8.5, 11, 8),
    "Raita": ("1 small bowl", 100, 60, 3, 5, 3),
    "Milk (whole)": ("1 glass", 250, 155, 8, 12, 8),
    "Lassi (sweet)": ("1 glass", 250, 220, 7, 35, 6),
    "Lassi (namkeen)": ("1 glass", 250, 120, 7, 10, 6),
    # Drinks
    "Chai (milk, 1 tsp sugar)": ("1 cup", 150, 75, 2.5, 10, 2.7),
    "Doodh patti (2 tsp sugar)": ("1 mug", 200, 110, 4, 14, 4),
    "Soft drink": ("1 can (330 ml)", 330, 140, 0, 35, 0),
    # Snacks & sweets
    "Samosa (aloo)": ("1 samosa", 60, 170, 3, 20, 9),
    "Pakoray": ("5 pieces", 75, 220, 6, 20, 13),
    "Chana chaat": ("1 plate", 200, 250, 9, 40, 6),
    "Dahi bhalla": ("1 plate", 200, 280, 9, 40, 9),
    "Suji halwa": ("1 serving", 100, 330, 4, 45, 15),
    "Kheer": ("1 bowl", 150, 230, 6, 35, 7),
    "Gulab jamun": ("1 piece", 40, 150, 2, 22, 6),
    "Jalebi": ("2 pieces", 50, 200, 1, 30, 8.5),
    "Mixed nuts": ("1 handful", 30, 175, 5, 7, 15),
    # Fruit
    "Banana": ("1 medium", 118, 105, 1.3, 27, 0.4),
    "Apple": ("1 medium", 180, 95, 0.5, 25, 0.3),
    "Mango": ("1 cup slices", 165, 100, 1.4, 25, 0.6),
    "Khajoor (dates)": ("3 dates", 30, 85, 0.7, 22, 0.1),
}

# ---------------------------------------------------------------
# Saving and loading (one JSON file per user name)
# ---------------------------------------------------------------
def user_file(name):
    safe = re.sub(r"[^a-z0-9_-]", "", name.strip().lower().replace(" ", "_"))
    return DATA_DIR / f"{safe}.json"


def load_data(name):
    path = user_file(name)
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"profile": {}, "custom_foods": {}, "log": {}}


def save_data(name, data):
    DATA_DIR.mkdir(exist_ok=True)
    user_file(name).write_text(json.dumps(data, indent=2), encoding="utf-8")


# ---------------------------------------------------------------
# Calculations
# ---------------------------------------------------------------
def to_cm(value, unit, inches=0.0):
    if unit == "cm":
        return value
    if unit == "m":
        return value * 100
    return value * 30.48 + inches * 2.54  # feet + inches


def safety_block(profile):
    """Return a message if we should NOT give a calorie target."""
    if profile.get("age", 0) < 18:
        return ("Calorie targets aren't given for anyone under 18, because growing "
                "bodies have different needs. A registered dietitian or doctor can help "
                "you plan meals. You can still use the food log.")
    if profile.get("pregnant"):
        return ("Calorie targets aren't given during pregnancy or breastfeeding, because "
                "needs change week to week. Please ask your doctor or a registered "
                "dietitian for a plan. You can still use the food log.")
    return None


def calculate_target(p):
    """Mifflin-St Jeor BMR x activity factor + goal, never below the safe minimum.
    Returns a dict with every step so it can be shown to the user."""
    s = 5 if p["sex"] == "Male" else -161
    bmr = 10 * p["weight"] + 6.25 * p["height_cm"] - 5 * p["age"] + s
    factor = ACTIVITY[p["activity"]]
    tdee = bmr * factor
    adjust = GOALS[p["goal"]]
    raw = tdee + adjust
    minimum = SAFE_MIN[p["sex"]]
    target = max(raw, minimum)
    return {"s": s, "bmr": bmr, "factor": factor, "tdee": tdee, "adjust": adjust,
            "raw": raw, "minimum": minimum, "target": round(target),
            "floored": raw < minimum}


def all_foods(data):
    foods = {k: list(v) for k, v in FOODS.items()}
    for name, v in data["custom_foods"].items():
        foods[f"{name} (my food)"] = v
    return foods


def day_totals(entries):
    keys = ["kcal", "protein", "carbs", "fat"]
    return {k: sum(e[k] for e in entries) for k in keys}


# ---------------------------------------------------------------
# Groq (AI) - only for friendly text, never for the numbers
# ---------------------------------------------------------------
def ask_groq(prompt):
    try:
        from groq import Groq
        client = Groq(api_key=st.secrets["GROQ_API_KEY"])
        reply = client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[
                {"role": "system", "content": (
                    "You are a kind, practical nutrition helper for Pakistani adults. "
                    "Suggest everyday Pakistani foods in household portions. "
                    "Never shame, never use words like 'bad', 'cheat' or 'guilty'. "
                    "Never suggest eating less than the safe minimum or skipping meals. "
                    "Keep answers under 120 words, using short bullet points.")},
                {"role": "user", "content": prompt},
            ],
            temperature=0.6,
        )
        return reply.choices[0].message.content
    except KeyError:
        return "AI tips are off: add GROQ_API_KEY in the app's Secrets (see the guide)."
    except Exception as e:
        return f"Couldn't reach the AI right now. Please try again later. ({e})"


# ---------------------------------------------------------------
# Page setup and style (works in both light and dark theme)
# ---------------------------------------------------------------
st.set_page_config(page_title="Khana Tracker", page_icon="🍽️", layout="centered")
st.markdown("""
<style>
.stButton > button, .stDownloadButton > button, .stFormSubmitButton > button {
    min-height: 3rem; font-size: 1.05rem; border-radius: 12px; width: 100%;
}
div[data-testid="stMetric"] {
    border: 1px solid rgba(128,128,128,0.25); border-radius: 14px; padding: 12px 16px;
}
h1 { font-size: 2rem !important; }
</style>
""", unsafe_allow_html=True)

st.title("🍽️ Khana Tracker")
st.caption("Track your daily food in roti, bowls and cups, not just grams.")

# ---------------------------------------------------------------
# Sign in with a simple name (keeps each person's data separate)
# ---------------------------------------------------------------
with st.sidebar:
    st.header("👤 Your name")
    username = st.text_input("Enter a name to load or start your tracker",
                             value=st.session_state.get("username", ""))
    st.caption("Use the same name every time to see your saved data. "
               "Tip: switch light / dark mode from the ⋮ menu → Settings.")

if not username.strip() or not re.sub(r"[^a-z0-9]", "", username.lower()):
    st.info("👈 Type your name in the sidebar to begin.")
    st.stop()

st.session_state.username = username
data = load_data(username)
today = datetime.now(APP_TZ).date()

tab_dash, tab_log, tab_profile, tab_foods = st.tabs(
    ["📊 Dashboard", "📝 Food log", "👤 Profile", "🥘 My foods"])

# ---------------------------------------------------------------
# PROFILE
# ---------------------------------------------------------------
with tab_profile:
    p = data["profile"]
    st.subheader("Your profile")
    unit = st.radio("Height unit", ["cm", "ft + in", "m"], horizontal=True)
    with st.form("profile_form"):
        age = st.number_input("Age (years)", 10, 100, int(p.get("age", 25)))
        sex = st.radio("Sex", ["Male", "Female"], horizontal=True,
                       index=0 if p.get("sex", "Male") == "Male" else 1)
        pregnant = st.checkbox("I am pregnant or breastfeeding",
                               value=p.get("pregnant", False))

        inches = 0.0
        if unit == "cm":
            h = st.number_input("Height (cm)", 100.0, 230.0, float(p.get("height_cm", 165.0)))
        elif unit == "m":
            h = st.number_input("Height (m)", 1.00, 2.30, float(p.get("height_cm", 165.0)) / 100)
        else:
            total_in = float(p.get("height_cm", 165.0)) / 2.54
            c1, c2 = st.columns(2)
            h = c1.number_input("Feet", 3, 7, int(total_in // 12))
            inches = c2.number_input("Inches", 0.0, 11.9, round(total_in % 12, 1))

        weight = st.number_input("Weight (kg)", 30.0, 250.0, float(p.get("weight", 65.0)))
        act_list = list(ACTIVITY)
        activity = st.selectbox("Activity level", act_list,
                                index=act_list.index(p.get("activity", act_list[1])))
        goal_list = list(GOALS)
        goal = st.radio("Goal", goal_list, horizontal=True,
                        index=goal_list.index(p.get("goal", goal_list[0])))

        if st.form_submit_button("💾 Save profile"):
            data["profile"] = {
                "age": int(age), "sex": sex,
                "pregnant": bool(pregnant and sex == "Female"),
                "height_cm": round(to_cm(h, unit if unit != "ft + in" else "ft", inches), 1),
                "weight": float(weight), "activity": activity, "goal": goal,
            }
            save_data(username, data)
            st.success("Profile saved.")
            st.rerun()

    # Show the calculation step by step
    p = data["profile"]
    if p:
        block = safety_block(p)
        if block:
            st.warning(block)
        else:
            c = calculate_target(p)
            st.subheader("How your daily target is calculated")
            st.markdown(f"""
**Step 1 – BMR (Mifflin-St Jeor)**, the energy your body uses at rest:
`10 × weight + 6.25 × height − 5 × age {'+ 5' if c['s'] > 0 else '− 161'}`
= 10 × {p['weight']} + 6.25 × {p['height_cm']} − 5 × {p['age']} {'+ 5' if c['s'] > 0 else '− 161'}
= **{c['bmr']:.0f} kcal**

**Step 2 – Activity**: {c['bmr']:.0f} × {c['factor']} = **{c['tdee']:.0f} kcal** (maintenance)

**Step 3 – Goal ({p['goal']})**: {c['tdee']:.0f} {'+' if c['adjust'] >= 0 else '−'} {abs(c['adjust'])} = **{c['raw']:.0f} kcal**
""")
            if c["floored"]:
                st.info(f"Raised to the safe minimum of **{c['minimum']} kcal/day**. "
                        "Eating less than this is hard to do safely without medical support.")
            st.success(f"🎯 Your daily target: **{c['target']} kcal**")

# Work out the target once for the other tabs
target = None
if data["profile"] and not safety_block(data["profile"]):
    target = calculate_target(data["profile"])["target"]

# ---------------------------------------------------------------
# FOOD LOG
# ---------------------------------------------------------------
with tab_log:
    day = st.date_input("Day", value=today, max_value=today)
    day_key = day.isoformat()
    entries = data["log"].setdefault(day_key, [])
    foods = all_foods(data)

    st.subheader("➕ Add food")
    with st.form("add_food", clear_on_submit=True):
        meal = st.selectbox("Meal", MEALS)
        food = st.selectbox("Food", sorted(foods))
        servings = st.number_input("How many portions?", 0.25, 20.0, 1.0, step=0.25,
                                   help="Example: 2 for two roti, 0.5 for half a plate")
        st.caption(f"1 portion of {food} = {foods[food][0]} "
                   f"(~{foods[food][1]} g, {foods[food][2]} kcal)")
        if st.form_submit_button("Add to log"):
            portion, grams, kcal, pr, cb, ft = foods[food]
            entries.append({
                "id": uuid.uuid4().hex[:8], "meal": meal, "food": food,
                "portion": portion, "servings": servings,
                "grams": round(grams * servings), "kcal": round(kcal * servings),
                "protein": round(pr * servings, 1), "carbs": round(cb * servings, 1),
                "fat": round(ft * servings, 1),
                # keep per-portion values so editing stays accurate later
                "per": [grams, kcal, pr, cb, ft],
            })
            save_data(username, data)
            st.rerun()

    st.subheader(f"Logged on {day.strftime('%d %b %Y')}")
    if not entries:
        st.write("Nothing logged yet for this day.")
    for meal in MEALS:
        items = [e for e in entries if e["meal"] == meal]
        if not items:
            continue
        st.markdown(f"**{meal}** · {sum(e['kcal'] for e in items)} kcal")
        for e in items:
            label = f"{e['food']} × {e['servings']:g}  ({e['portion']})  —  {e['kcal']} kcal"
            with st.expander(label):
                new_meal = st.selectbox("Meal", MEALS, index=MEALS.index(e["meal"]),
                                        key=f"m_{e['id']}")
                new_serv = st.number_input("Portions", 0.25, 20.0, float(e["servings"]),
                                           step=0.25, key=f"s_{e['id']}")
                c1, c2 = st.columns(2)
                if c1.button("✏️ Save changes", key=f"save_{e['id']}"):
                    g, k, pr, cb, ft = e["per"]
                    e.update(meal=new_meal, servings=new_serv, grams=round(g * new_serv),
                             kcal=round(k * new_serv), protein=round(pr * new_serv, 1),
                             carbs=round(cb * new_serv, 1), fat=round(ft * new_serv, 1))
                    save_data(username, data)
                    st.rerun()
                if c2.button("🗑️ Delete", key=f"del_{e['id']}"):
                    data["log"][day_key] = [x for x in entries if x["id"] != e["id"]]
                    save_data(username, data)
                    st.rerun()

# ---------------------------------------------------------------
# MY FOODS (custom foods)
# ---------------------------------------------------------------
with tab_foods:
    st.subheader("Add your own food")
    st.caption("Check the packet label, or weigh your home portion once.")
    with st.form("custom_food", clear_on_submit=True):
        name = st.text_input("Food name", placeholder="e.g. Ammi's daal")
        portion = st.text_input("Portion", placeholder="e.g. 1 bowl")
        c1, c2 = st.columns(2)
        grams = c1.number_input("Grams per portion", 1, 2000, 100)
        kcal = c2.number_input("Calories per portion", 0, 3000, 100)
        c3, c4, c5 = st.columns(3)
        pr = c3.number_input("Protein (g)", 0.0, 300.0, 0.0)
        cb = c4.number_input("Carbs (g)", 0.0, 300.0, 0.0)
        ft = c5.number_input("Fat (g)", 0.0, 300.0, 0.0)
        if st.form_submit_button("💾 Save food"):
            if name.strip() and portion.strip():
                data["custom_foods"][name.strip()] = [portion.strip(), grams, kcal, pr, cb, ft]
                save_data(username, data)
                st.success(f"Saved {name}. It's now in the food list.")
                # Gentle check: do the macros roughly match the calories?
                est = pr * 4 + cb * 4 + ft * 9
                if est and abs(est - kcal) > 0.25 * max(kcal, 1):
                    st.info(f"Note: protein, carbs and fat add up to about {est:.0f} kcal. "
                            "You may want to double-check the numbers.")
            else:
                st.error("Please enter a name and a portion.")

    if data["custom_foods"]:
        st.subheader("My saved foods")
        for n, v in list(data["custom_foods"].items()):
            c1, c2 = st.columns([4, 1])
            c1.write(f"**{n}**: {v[0]}, {v[1]} g, {v[2]} kcal, P {v[3]} / C {v[4]} / F {v[5]}")
            if c2.button("🗑️", key=f"delfood_{n}"):
                del data["custom_foods"][n]
                save_data(username, data)
                st.rerun()

    with st.expander("📚 See the built-in food list"):
        df = pd.DataFrame(
            [(k, *v) for k, v in FOODS.items()],
            columns=["Food", "Portion", "Grams", "kcal", "Protein g", "Carbs g", "Fat g"])
        st.dataframe(df, hide_index=True, width="stretch")
        st.caption("Typical home-cooked values. Oil and recipe size change the real number.")

    st.subheader("Backup")
    st.download_button("⬇️ Download my data", json.dumps(data, indent=2),
                       file_name=f"{user_file(username).stem}_backup.json")
    up = st.file_uploader("Restore from a backup file", type="json")
    if up and st.button("♻️ Restore backup"):
        data = json.loads(up.read())
        save_data(username, data)
        st.success("Backup restored.")
        st.rerun()

# ---------------------------------------------------------------
# DASHBOARD
# ---------------------------------------------------------------
with tab_dash:
    t = day_totals(data["log"].get(today.isoformat(), []))
    st.subheader(f"Today · {today.strftime('%A, %d %b')}")

    if not data["profile"]:
        st.info("Fill in the 👤 Profile tab to get your daily target.")
    elif target is None:
        st.warning(safety_block(data["profile"]))

    c1, c2 = st.columns(2)
    c1.metric("Eaten", f"{t['kcal']:.0f} kcal")
    if target:
        left = target - t["kcal"]
        c2.metric("Remaining" if left >= 0 else "Above target",
                  f"{abs(left):.0f} kcal")
        st.progress(min(t["kcal"] / target, 1.0), text=f"Target: {target} kcal")
        if left < 0:
            st.caption("Some days are bigger than others, and that's normal. "
                       "Your weekly pattern matters more than one day.")

    m1, m2, m3 = st.columns(3)
    m1.metric("Protein", f"{t['protein']:.0f} g")
    m2.metric("Carbs", f"{t['carbs']:.0f} g")
    m3.metric("Fat", f"{t['fat']:.0f} g")

    # 7-day trend
    st.subheader("Last 7 days")
    days = [today - timedelta(days=i) for i in range(6, -1, -1)]
    trend = pd.DataFrame({
        "Day": [d.strftime("%a %d") for d in days],
        "Eaten": [day_totals(data["log"].get(d.isoformat(), []))["kcal"] for d in days],
    }).set_index("Day")
    if target:
        trend["Target"] = target
    st.line_chart(trend)
    logged = [v for v in trend["Eaten"] if v > 0]
    if logged:
        st.caption(f"Average on days you logged: {sum(logged) / len(logged):.0f} kcal")

    # AI tip from Groq
    st.subheader("💡 Meal idea")
    if st.button("Suggest something for my next meal"):
        left_txt = f"{target - t['kcal']:.0f} kcal left today" if target else "no set target"
        prompt = (f"I have eaten {t['kcal']:.0f} kcal today ({t['protein']:.0f} g protein, "
                  f"{t['carbs']:.0f} g carbs, {t['fat']:.0f} g fat) and have {left_txt}. "
                  "Suggest 2-3 Pakistani meal options with household portions.")
        with st.spinner("Thinking..."):
            st.markdown(ask_groq(prompt))
    st.caption("AI ideas are general suggestions, not medical advice. "
               "All calorie numbers in this app are calculated, not AI-generated.")
