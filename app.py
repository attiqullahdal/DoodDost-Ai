import streamlit as st
import pandas as pd
import logic

st.set_page_config(
    page_title="DoodhDost AI | دودھ دوست",
    page_icon="🐃",
    layout="wide",
)

# Load data safely using Part 2 logic
df = logic.load_data()

st.title("🐃 DoodhDost AI | دودھ دوست")
st.caption("Dec 2026 PBS/Mandi Benchmarks • Farm Logic & Data Integration")

tab_dash, tab_feed, tab_rate, tab_ai = st.tabs(
    ["Dashboard", "Feed Planner", "Fair Rate", "AI Assistant"]
)

# --- TAB 1: DASHBOARD ---
with tab_dash:
    summary = logic.get_herd_summary(df)
    alerts = logic.check_yield_drop(df)

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Milk Today (L)", f"{summary.get('total_litres_today', 0):.1f}")
    col2.metric("Avg Fat %", f"{summary.get('avg_fat_percent', 0):.2f}%")
    col3.metric("Active Alerts", len(alerts))
    col4.metric(
        "Potential Monthly Loss (Rs)",
        f"{sum(a.get('monthly_loss_rs', 0) for a in alerts):,.0f}",
    )

    st.subheader("7-Day Milk Yield Trend")
    if not df.empty and {"date", "animal", "litres"}.issubset(df.columns):
        pivot_df = df.pivot_table(
            index="date", columns="animal", values="litres", aggfunc="sum"
        )
        st.line_chart(pivot_df)

    st.subheader("Health & Yield Alerts")
    if alerts:
        for alert in alerts:
            st.error(
                f"**{alert.get('animal', 'Animal')}**: "
                f"{alert.get('drop_percent', 0):.1f}% drop "
                f"(~Rs. {alert.get('daily_loss_rs', 0):,.2f}/day | "
                f"Rs. {alert.get('monthly_loss_rs', 0):,.2f}/month)\n\n"
                f"**Possible cause:** {alert.get('possible_cause', '')}\n\n"
                f"**Action:** {alert.get('recommended_action', '')}"
            )
    else:
        st.success("All animals are within normal yield ranges.")

    with st.expander("+ Add Today's Milk / آج کا دودھ درج کریں"):
        with st.form("add_record_form"):
            animal_name = st.text_input("Animal Name", value="Rani")
            breed = st.text_input("Breed", value="Nili-Ravi Buffalo")
            litres = st.number_input("Litres", min_value=0.0, value=12.0, step=0.1)
            fat = st.number_input("Fat %", min_value=0.0, max_value=15.0, value=6.5, step=0.1)
            snf = st.number_input("SNF %", min_value=0.0, max_value=15.0, value=8.8, step=0.1)
            temp_c = st.number_input("Temperature (°C)", min_value=-5.0, max_value=55.0, value=22.0, step=0.5)
            submitted = st.form_submit_button("Save Record")
            if submitted:
                try:
                    logic.add_animal_record(animal_name, breed, litres, fat, snf, temp_c)
                    st.success(f"Saved record for {animal_name}. Refreshing...")
                    st.rerun()
                except ValueError as e:
                    st.error(f"Input error: {e}")

# --- TAB 2: FEED PLANNER ---
with tab_feed:
    st.subheader("Daily Feed Ration & Budget Planner")
    animals = sorted(df["animal"].unique().tolist()) if "animal" in df.columns and not df.empty else ["Rani", "Gori", "Heera"]
    selected_animal = st.selectbox("Select Animal", animals)
    budget = st.number_input(
        "Daily Budget (Rs/day)", min_value=100.0, value=1050.0, step=50.0
    )

    if st.button("Make Plan / منصوبہ بنائیں"):
        try:
            plan = logic.recommend_feed_plan(daily_budget_rs=budget)
            st.success(
                f"Estimated Daily Cost: **Rs. {plan.get('total_daily_cost_rs', 0):,.2f}** "
                f"(Budget: Rs. {plan.get('daily_budget_rs', budget):,.2f})"
            )
            c1, c2 = st.columns(2)
            with c1:
                st.markdown("**Morning Ration**")
                st.write(f"- Green Fodder: {plan.get('morning_green_fodder_kg', 0)} kg")
                st.write(f"- Bhusa: {plan.get('morning_bhusa_kg', 0)} kg")
                st.write(f"- Wanda: {plan.get('morning_wanda_kg', 0)} kg")
                st.write(f"- Banola Khal: {plan.get('morning_khal_kg', 0)} kg")
                st.write(f"- Mineral Mix: {plan.get('morning_mineral_mix_kg', 0)} kg")
            with c2:
                st.markdown("**Evening Ration**")
                st.write(f"- Green Fodder: {plan.get('evening_green_fodder_kg', 0)} kg")
                st.write(f"- Bhusa: {plan.get('evening_bhusa_kg', 0)} kg")
                st.write(f"- Wanda: {plan.get('evening_wanda_kg', 0)} kg")
                st.write(f"- Banola Khal: {plan.get('evening_khal_kg', 0)} kg")
                st.write(f"- Mineral Mix: {plan.get('evening_mineral_mix_kg', 0)} kg")
            st.info(plan.get("nutrition_warning", ""))
        except ValueError as e:
            st.error(f"Could not generate plan: {e}")

# --- TAB 3: FAIR RATE ---
with tab_rate:
    st.subheader("Fair Milk Rate Calculator (PBS Dec 2026)")
    cities = list(logic.CITY_BENCHMARKS.keys())
    city = st.selectbox("City / Mandi Benchmark", cities)
    litres_sold = st.number_input("Litres Sold per Day", min_value=0.1, value=35.0, step=1.0)
    fat_pct = st.number_input("Fat %", min_value=1.0, max_value=12.0, value=6.8, step=0.1)
    dodhi_offer = st.number_input("Dodhi's Offer (Rs/L)", min_value=50.0, value=185.0, step=5.0)

    try:
        details = logic.get_rate_details(litres_sold, fat_pct, dodhi_offer, city=city)
        m1, m2, m3 = st.columns(3)
        m1.metric("Fair Rate (Rs/L)", f"{details.get('fair_rate_per_litre', 0):.1f}")
        m2.metric("Total Fair Value (Rs/day)", f"{details.get('fair_total_rs', 0):,.0f}")
        diff = details.get("difference_rs", 0)
        m3.metric("Daily Gap vs Dodhi (Rs)", f"{diff:,.0f}")
        if not details.get("buyer_offer_is_higher", False) and diff > 0:
            st.warning(
                f"You lose **Rs. {diff:,.0f}/day** (**Rs. {details.get('monthly_loss_rs', diff * 30):,.0f}/month**) at this Dodhi offer."
            )
        else:
            st.success("The offered rate meets or exceeds the fair benchmark.")
    except ValueError as e:
        st.error(f"Calculation error: {e}")

# --- TAB 4: AI ASSISTANT ---
with tab_ai:
    st.subheader("Record or Type Your Question in Urdu / اردو میں سوال پوچھیں")
    audio_value = st.audio_input("Record voice question")
    user_text = st.text_input("Or type here / یا لکھیں...")
    if audio_value or user_text:
        st.info("Ready to connect to `ai.py` (Groq/Gemini) using verified herd summary & alert data from `logic.py`.")