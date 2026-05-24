import streamlit as st
import numpy as np
import pandas as pd
import plotly.graph_objects as go

st.set_page_config(page_title="Buy vs Rent Calculator", page_icon="🏠", layout="wide")

PLOTLY_TEMPLATE = "plotly_dark"
COLORS = ["#e74c3c", "#e67e22", "#f1c40f", "#2ecc71", "#3498db"]

st.title("🏠 Home Purchase vs Renting — Long-Term Investment Comparison")
st.markdown("*Compare the true financial cost of buying vs renting across multiple mortgage terms.*")

# ─── SIDEBAR ──────────────────────────────────────────────────────────────────

st.sidebar.header("📋 General Assumptions")
analysis_years    = st.sidebar.slider("Analysis horizon (years)", 5, 40, 30)
inflation_rate    = st.sidebar.number_input("Annual inflation rate (%)", 0.0, 10.0, 3.0, 0.1) / 100
investment_return = st.sidebar.number_input(
    "Alternative investment return (% /yr, if renting)", 0.0, 20.0, 7.0, 0.1,
    help="Expected annual return if savings invested in stocks/index funds instead.") / 100

st.sidebar.header("🏡 Home Purchase Inputs")
home_price       = st.sidebar.number_input("Home price ($)", 50_000, 5_000_000, 400_000, 5_000)
down_payment_pct = st.sidebar.number_input("Down payment (%)", 0.0, 100.0, 20.0, 0.5) / 100
mortgage_rate    = st.sidebar.number_input("Mortgage interest rate (% /yr)", 1.0, 15.0, 6.75, 0.05) / 100
mortgage_terms   = st.sidebar.multiselect(
    "Mortgage terms to compare (years)", [5, 10, 15, 20, 30], default=[15, 20, 30])

st.sidebar.subheader("Buying Costs")
closing_cost_buy_pct  = st.sidebar.number_input(
    "Closing costs — buy (%)", 0.0, 10.0, 3.0, 0.1, help="Typical 2–5%.") / 100
property_tax_rate     = st.sidebar.number_input("Property tax rate (% /yr)", 0.0, 5.0, 1.2, 0.05) / 100
home_insurance_annual = st.sidebar.number_input("Home insurance ($/yr)", 0, 20_000, 1_500, 100)
hoa_monthly           = st.sidebar.number_input("HOA fee ($/mo)", 0, 2_000, 0, 25)
maintenance_pct       = st.sidebar.number_input(
    "Maintenance & repairs (% of home value /yr)", 0.0, 5.0, 1.0, 0.1,
    help="Rule of thumb: 1–2%.") / 100
pmi_rate              = st.sidebar.number_input(
    "PMI rate (% /yr, if down < 20%)", 0.0, 3.0, 0.5, 0.05,
    help="Applies until loan balance ≤ 80% of original purchase price.") / 100
water_bill_monthly    = st.sidebar.number_input(
    "Water bill ($/mo)", 0, 500, 80, 5,
    help="Monthly water/sewer bill. Inflation-adjusted each year.")

st.sidebar.subheader("Selling Costs (end of horizon)")
selling_cost_pct   = st.sidebar.number_input(
    "Selling costs / agent commission (%)", 0.0, 10.0, 6.0, 0.1) / 100
home_appreciation  = st.sidebar.number_input(
    "Home appreciation rate (% /yr)", -5.0, 15.0, 3.5, 0.1) / 100
cap_gains_tax_rate = st.sidebar.number_input(
    "Capital gains tax rate on home sale (%)", 0.0, 40.0, 0.0, 0.5,
    help="Federal exclusion: $250k single / $500k married. Set 0 if under exclusion.") / 100

st.sidebar.subheader("Tax Benefits (Itemized Deductions)")
marginal_tax_rate  = st.sidebar.number_input(
    "Marginal income tax rate (%)", 0.0, 50.0, 22.0, 1.0,
    help="Applied to deductions exceeding the standard deduction.") / 100
itemize_deductions = st.sidebar.checkbox("Itemize deductions?", value=True,
    help="Enable Mortgage Interest Deduction + Property Tax Deduction.")
standard_deduction = st.sidebar.number_input(
    "Standard deduction ($)", 0, 100_000, 29_200, 100,
    help="2024: $14,600 single / $29,200 married filing jointly.")
salt_cap           = st.sidebar.number_input(
    "SALT cap — property tax deduction limit ($/yr)", 0, 50_000, 10_000, 500,
    help="IRS SALT cap: max $10,000/yr for state & local tax deduction (since TCJA 2017).")

st.sidebar.header("🏢 Renting Inputs")
monthly_rent             = st.sidebar.number_input("Monthly rent ($)", 100, 20_000, 2_000, 50)
rent_increase_annual     = st.sidebar.number_input("Annual rent increase (%)", 0.0, 15.0, 3.0, 0.1) / 100
renters_insurance_annual = st.sidebar.number_input("Renters insurance ($/yr)", 0, 5_000, 200, 50)
security_deposit_months  = st.sidebar.number_input(
    "Security deposit (months of rent)", 0.0, 3.0, 1.0, 0.5)
closing_cost_rent        = st.sidebar.number_input(
    "Move-in costs: broker fee + misc ($)", 0, 10_000, 0, 100)
utilities_delta          = st.sidebar.number_input(
    "Extra utilities vs renting ($/mo, + = buying costs more)", -500, 2000, 150, 25,
    help="Buying typically costs more (yard, trash, higher electric). Excludes water bill above.")

# ─── DERIVED CONSTANTS ────────────────────────────────────────────────────────

down_payment     = home_price * down_payment_pct
security_deposit = monthly_rent * security_deposit_months
principal        = home_price - down_payment


# ─── CALCULATION ENGINE ───────────────────────────────────────────────────────

def compute_amortization(prin, annual_rate, term_years):
    n, r = term_years * 12, annual_rate / 12
    monthly = (prin * r * (1 + r)**n / ((1 + r)**n - 1)) if r > 0 else prin / n
    balance, yearly = prin, []
    for yr in range(1, term_years + 1):
        yi, yp = 0.0, 0.0
        for _ in range(12):
            interest = balance * r
            princ    = monthly - interest
            balance -= princ
            yi += interest; yp += princ
        balance = max(balance, 0.0)
        yearly.append({"year": yr, "balance": balance, "yr_interest": yi,
                       "yr_principal": yp, "monthly_payment": monthly})
    return monthly, yearly


def _tax_saving(yr_interest, yr_prop_tax, has_mortgage):
    """
    Compute annual tax saving from itemizing vs standard deduction.
    Mortgage Interest Deduction: full interest (no cap for loans ≤ $750k).
    Property Tax Deduction:      capped at SALT limit every year.
    Benefit = max(0, total_itemized - standard_deduction) × marginal_rate.
    """
    if not itemize_deductions:
        return 0.0
    mort_deduction = yr_interest if has_mortgage else 0.0
    prop_deduction = min(yr_prop_tax, salt_cap)           # SALT cap applies every year
    total_itemized = mort_deduction + prop_deduction
    return max(0.0, total_itemized - standard_deduction) * marginal_tax_rate


def simulate_buying(term_years, horizon_years):
    """
    Net Position = Net Sale Proceeds − Total Costs (all-in: upfront + all yearly costs).
    Tax deductions: Mortgage Interest + Property Tax (SALT-capped), both vs standard deduction.
    """
    monthly_payment, amort = compute_amortization(principal, mortgage_rate, term_years)
    amort_by_year = {r["year"]: r for r in amort}

    upfront         = down_payment + home_price * closing_cost_buy_pct
    cumulative_cost = upfront
    home_value      = home_price
    yearly_results  = []
    cum_interest    = 0.0
    cum_tax_savings = 0.0

    for yr in range(1, horizon_years + 1):
        home_value *= (1 + home_appreciation)

        if yr <= term_years:
            row      = amort_by_year[yr]
            yr_int   = row["yr_interest"]
            yr_mort  = monthly_payment * 12
            loan_bal = row["balance"]
            pmi_cost = principal * pmi_rate if loan_bal > 0.80 * home_price else 0.0
        else:
            yr_int = yr_mort = loan_bal = pmi_cost = 0.0

        yr_prop_tax  = home_value * property_tax_rate
        yr_insurance = home_insurance_annual * (1 + inflation_rate) ** (yr - 1)
        yr_hoa       = hoa_monthly * 12 * (1 + inflation_rate) ** (yr - 1)
        yr_maint     = home_value * maintenance_pct
        yr_util      = utilities_delta * 12 * (1 + inflation_rate) ** (yr - 1)
        yr_water     = water_bill_monthly * 12 * (1 + inflation_rate) ** (yr - 1)

        # Mortgage Interest Deduction + Property Tax Deduction (SALT-capped)
        tax_saving = _tax_saving(yr_int, yr_prop_tax, yr <= term_years)
        cum_tax_savings += tax_saving

        yr_cost = (yr_mort + yr_prop_tax + yr_insurance + yr_hoa +
                   yr_maint + pmi_cost + yr_util + yr_water - tax_saving)
        cumulative_cost += yr_cost
        cum_interest    += yr_int

        yearly_results.append({
            "year": yr, "home_value": home_value, "loan_balance": loan_bal,
            "equity": home_value - loan_bal, "cumulative_cost": cumulative_cost,
            "cumulative_interest": cum_interest, "cumulative_tax_savings": cum_tax_savings,
            "yr_mortgage_payment": yr_mort, "yr_property_tax": yr_prop_tax,
            "yr_insurance": yr_insurance, "yr_maintenance": yr_maint,
            "yr_hoa": yr_hoa, "yr_pmi": pmi_cost, "yr_water": yr_water,
        })

    final    = yearly_results[-1]
    fhv      = final["home_value"]
    flb      = final["loan_balance"]
    sell_c   = fhv * selling_cost_pct
    cg_tax   = max(0.0, fhv - home_price) * cap_gains_tax_rate
    net_sale = fhv - flb - sell_c - cg_tax
    true_net = net_sale - cumulative_cost

    # Year-1 monthly all-in cost (for delta comparison and table column)
    yr1               = yearly_results[0]
    yr1_pmi_mo        = yr1["yr_pmi"] / 12
    monthly_all_in    = (monthly_payment
                         + yr1["yr_insurance"] / 12
                         + yr1["yr_property_tax"] / 12
                         + yr1_pmi_mo)

    return {
        "term": term_years, "monthly_payment": monthly_payment,
        "monthly_pmt_ins_tax_pmi": monthly_all_in,   # ← table column
        "upfront": upfront, "total_costs": cumulative_cost,
        "net_sale_proceeds": net_sale, "final_equity": final["equity"],
        "final_home_value": fhv, "cumulative_interest": cum_interest,
        "tax_savings": cum_tax_savings, "true_net": true_net, "yearly": yearly_results,
    }


def simulate_renting(horizon_years, buying_upfront, monthly_mortgage, mort_term,
                     yr1_pmi_annual):
    """
    Renting simulation.
    Renter invests buying_upfront on day 1 at investment_return.
    Each year: invest max(0, buy_housing_cost − rent_housing_cost).
    Buy housing cost = Mortgage P&I + Home Insurance + Property Tax + PMI.
    Net Position = Portfolio Value − Net Costs (security deposit returned at end).
    """
    upfront_rent    = security_deposit + closing_cost_rent
    cumulative_cost = upfront_rent
    portfolio_value = buying_upfront
    monthly_rent_cur = monthly_rent
    yearly_results  = []

    for yr in range(1, horizon_years + 1):
        home_val_yr = home_price * (1 + home_appreciation) ** yr

        # Annual buy housing cost: Mortgage P&I + Insurance + Property Tax + PMI
        if yr <= mort_term:
            annual_mort = monthly_mortgage * 12
            # PMI: check if still applies (loan balance vs original price)
            # Approximate loan balance using linear decay for speed; full amort used in buying sim
            annual_pmi  = yr1_pmi_annual  # conservative: use yr1 PMI (drops off in reality)
        else:
            annual_mort = 0.0
            annual_pmi  = 0.0

        annual_buy_housing = (annual_mort
                              + home_insurance_annual * (1 + inflation_rate) ** (yr - 1)
                              + home_val_yr * property_tax_rate
                              + annual_pmi)

        # Annual rent housing cost
        yr_rent = monthly_rent_cur * 12
        yr_rins = renters_insurance_annual * (1 + inflation_rate) ** (yr - 1)
        annual_rent_housing = yr_rent + yr_rins

        # Renter invests the monthly savings
        annual_delta = max(0.0, annual_buy_housing - annual_rent_housing)

        cumulative_cost += annual_rent_housing
        portfolio_value  = portfolio_value * (1 + investment_return) + annual_delta

        yearly_results.append({
            "year": yr, "cumulative_cost": cumulative_cost,
            "portfolio_value": portfolio_value,
            "yr_rent": yr_rent, "yr_insurance": yr_rins,
            "monthly_rent": monthly_rent_cur, "annual_delta": annual_delta,
        })
        monthly_rent_cur *= (1 + rent_increase_annual)

    net_costs = cumulative_cost - security_deposit
    true_net  = portfolio_value - net_costs
    return {
        "total_costs": cumulative_cost, "net_costs": net_costs,
        "portfolio_value": portfolio_value, "upfront": upfront_rent,
        "true_net": true_net, "yearly": yearly_results,
    }


# ─── RUN SIMULATIONS ──────────────────────────────────────────────────────────

if not mortgage_terms:
    st.warning("Select at least one mortgage term in the sidebar.")
    st.stop()

buy_results = {t: simulate_buying(t, analysis_years) for t in sorted(mortgage_terms)}

rent_results = {}
for t in sorted(mortgage_terms):
    r = buy_results[t]
    yr1_pmi = r["yearly"][0]["yr_pmi"]
    rent_results[t] = simulate_renting(
        analysis_years, r["upfront"],
        r["monthly_payment"], t, yr1_pmi
    )

ref_term    = sorted(mortgage_terms)[0]
rent_result = rent_results[ref_term]

# ─── FIXED HORIZON SIMULATIONS (5/10/15/20/30 yr) ────────────────────────────
# Run buy + rent for each fixed horizon regardless of sidebar analysis_years.
# Each mortgage term paired with its own rent scenario (renter invests monthly savings).

FIXED_HORIZONS = [5, 10, 15, 20, 30]

horizon_buy  = {}   # horizon_buy[horizon][term]  = simulate_buying result
horizon_rent = {}   # horizon_rent[horizon][term]  = simulate_renting result

for h in FIXED_HORIZONS:
    horizon_buy[h]  = {}
    horizon_rent[h] = {}
    for t in sorted(mortgage_terms):
        br = simulate_buying(t, h)
        horizon_buy[h][t] = br
        yr1_pmi_h = br["yearly"][0]["yr_pmi"]
        horizon_rent[h][t] = simulate_renting(h, br["upfront"], br["monthly_payment"], t, yr1_pmi_h)

# ─── METRIC EXPLANATION ───────────────────────────────────────────────────────

with st.expander("ℹ️ What do these metrics mean?", expanded=False):
    col_a, col_b = st.columns(2)
    with col_a:
        st.markdown("""
**🏡 Home Value (yr N)**
> Purchase price × (1 + appreciation)ᴺ. Raw market value — NOT what you pocket after fees.

---

**💵 Net Sale Proceeds**
> ```
> Home Value
> − Remaining Loan Balance
> − Selling Costs (agent %)
> − Capital Gains Tax
> ```

---

**💳 Monthly Pmt + Ins + Tax + PMI**
> Year-1 monthly housing cost used for renter's savings delta:
> ```
> Mortgage P&I
> + Home Insurance / 12
> + Property Tax / 12
> + PMI / 12  (if LTV > 80%)
> ```
""")
    with col_b:
        st.markdown("""
**📦 Total Costs**
> ```
> Down Payment + Closing Costs
> + Mortgage Payments (P&I)
> + Property Tax + Insurance
> + HOA + Maintenance + PMI
> + Utilities Delta + Water Bill
> − Tax Savings (MID + PTD)
> ```
> MID = Mortgage Interest Deduction.
> PTD = Property Tax Deduction (SALT-capped).
> Benefit = max(0, MID + PTD − Standard Deduction) × tax rate.

---

**📈 Net Position**
> ```
> Buy:  Net Sale Proceeds − Total Costs
> Rent: Portfolio Value − Net Costs Paid
>       (security deposit refunded)
> ```
> Positive = wealth gained. Delta = Buy − Rent. Green = buying won.
> Renter also invests monthly savings vs mortgage + ins + tax + PMI.
""")

# ─── HORIZON COST SUMMARY TABLE ──────────────────────────────────────────────

st.header("🗓️ Buy vs Rent — Cost Summary Across All Horizons")
st.caption(
    "All costs fully loaded: down payment, closing, mortgage, tax, insurance, HOA, "
    "maintenance, PMI, utilities, water, minus tax savings. "
    "Renter invests down payment + monthly savings. Net Position = what you walk away with."
)

with st.expander("ℹ️ What does each column mean?", expanded=False):
    st.markdown("""
Each row = a **holding period** — how long you live there before selling.
Mortgage term and holding period are separate:
a 15-yr mortgage with a 5-yr horizon means you sell after 5 years with ~10 years of loan balance still owed.

---

#### 🏡 Buying Columns

**Buy — Total Costs**
Every dollar that left your wallet from day 1 through sale day:
```
Down Payment
+ Closing Costs (buy)
+ All Mortgage Payments (P&I) for the holding period
+ Property Tax (each year, grows with home appreciation)
+ Home Insurance (each year, inflation-adjusted)
+ HOA (each year, inflation-adjusted)
+ Maintenance (each year, grows with home value)
+ PMI (until loan balance ≤ 80% of purchase price)
+ Utilities Delta (extra vs renting, inflation-adjusted)
+ Water Bill (inflation-adjusted)
− Tax Savings (Mortgage Interest + Property Tax deductions, SALT-capped)
```

---

**Buy — Home Value**
Raw market value at time of sale:
```
Home Value = Purchase Price × (1 + appreciation rate) ^ holding_years
```
This is NOT what you pocket — selling fees and remaining loan balance come out next.

---

**Buy — Net Sale Proceeds**
Actual cash you receive at closing after selling:
```
Net Sale Proceeds = Home Value
                  − Remaining Loan Balance  (large at short horizons, $0 after payoff)
                  − Selling Costs           (agent commission % × home value)
                  − Capital Gains Tax       (on appreciation above purchase price)
```
At short horizons, the loan balance deduction is the biggest hit to proceeds.

---

**Buy — Net Position**
True financial result of the buy decision:
```
Buy Net Position = Net Sale Proceeds − Total Costs
```
- **Positive** → buying grew your wealth (you got back more than you spent)
- **Negative** → buying cost you money net (normal — housing is a cost, not always an investment)

Negative does NOT mean buying was wrong. Compare to Rent Net Position to see which path cost less.

---

#### 🏢 Renting Columns

**Rent — Total Costs**
Every dollar the renter spent over the same holding period:
```
Security Deposit       (included here, returned at end)
+ Move-in / Broker Fee (gone forever)
+ Rent (each year, grows at annual rent increase rate)
+ Renters Insurance (each year, inflation-adjusted)
```
Note: security deposit is in this total but refunded — so Net Position accounts for it.

---

**Rent — Portfolio Value**
What the renter's investments are worth at the end:
```
Day 1:  Invest the buying upfront (down payment + closing costs)
        → this money wasn't tied up in a house

Each year: invest max(0, buyer's full annual cost − renter's full annual cost)
           → when buying is more expensive month-to-month, renter invests the savings

Portfolio = all invested money compounded at the alternative investment return rate
```
At short horizons: portfolio is large because renter invests the big upfront + monthly savings.
At long horizons: after mortgage payoff, buying gets cheap — renter savings stop, portfolio just compounds.

---

**Rent — Net Position**
True financial result of the rent decision:
```
Rent Net Position = Portfolio Value − (Total Costs − Security Deposit returned)
```
- **Positive** → renting grew your wealth (portfolio beat total costs paid)
- **Negative** → renting cost you money net

---

#### ⚖️ Winner & Margin

**Winner** → whichever strategy has the higher Net Position at that horizon.

**Margin** → how decisively one strategy wins:
```
Margin = |Buy Net Position − Rent Net Position|
```
- **Large margin** → clear winner, robust to small assumption changes
- **Small margin** → close call — check the sensitivity heatmap to see if input changes flip the result
""")


for t in sorted(mortgage_terms):
    st.subheader(f"🏡 {t}-Year Mortgage vs 🏢 Renting + Investing")

    rows_h = []
    for h in FIXED_HORIZONS:
        br = horizon_buy[h][t]
        rr = horizon_rent[h][t]
        winner = "🏡 Buy" if br["true_net"] >= rr["true_net"] else "🏢 Rent"
        margin = abs(br["true_net"] - rr["true_net"])
        rows_h.append({
            "Horizon":                    f"{h} years",
            # ── BUYING ──────────────────────────────────────────────────────
            "Buy — Total Costs":          f"${br['total_costs']:,.0f}",
            "Buy — Home Value":           f"${br['final_home_value']:,.0f}",
            "Buy — Net Sale Proceeds":    f"${br['net_sale_proceeds']:,.0f}",
            "Buy — Net Position":         f"${br['true_net']:,.0f}",
            # ── RENTING ─────────────────────────────────────────────────────
            "Rent — Total Costs":         f"${rr['total_costs']:,.0f}",
            "Rent — Portfolio Value":     f"${rr['portfolio_value']:,.0f}",
            "Rent — Net Position":        f"${rr['true_net']:,.0f}",
            # ── VERDICT ─────────────────────────────────────────────────────
            "Winner":                     winner,
            "Margin":                     f"${margin:,.0f}",
        })

    df_h = pd.DataFrame(rows_h).set_index("Horizon")

    # Color winner column
    def highlight_winner(col):
        return [
            "background-color: #1a3d1a; color: #2ecc71" if v == "🏡 Buy"
            else "background-color: #3d1a1a; color: #e74c3c"
            for v in col
        ]

    styled = df_h.style.apply(highlight_winner, subset=["Winner"])
    st.dataframe(styled, width="stretch")

# Quick bar chart — Net Position by horizon for all terms + rent
st.markdown("#### 📊 Net Position by Horizon")
fig_hbar = go.Figure()
for i, t in enumerate(sorted(mortgage_terms)):
    fig_hbar.add_trace(go.Bar(
        name=f"Buy {t}yr",
        x=[f"{h}yr" for h in FIXED_HORIZONS],
        y=[horizon_buy[h][t]["true_net"] for h in FIXED_HORIZONS],
        marker_color=COLORS[i % len(COLORS)],
    ))
    fig_hbar.add_trace(go.Bar(
        name=f"Rent (vs {t}yr)",
        x=[f"{h}yr" for h in FIXED_HORIZONS],
        y=[horizon_rent[h][t]["true_net"] for h in FIXED_HORIZONS],
        marker_color=COLORS[i % len(COLORS)],
        marker_pattern_shape="/",
        opacity=0.6,
    ))

fig_hbar.add_hline(y=0, line_dash="dot", line_color="gray", line_width=1)
fig_hbar.update_layout(
    template=PLOTLY_TEMPLATE,
    barmode="group",
    xaxis_title="Holding Period",
    yaxis_title="Net Position ($)",
    height=420,
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
)
st.plotly_chart(fig_hbar, width="stretch")
st.caption("Solid bars = buying. Hatched bars = renting. Above zero = wealth gained. Below zero = net loss vs starting capital.")

st.divider()

# ─── SUMMARY CARDS ────────────────────────────────────────────────────────────

st.header(f"📊 Summary at Year {analysis_years}")

cols = st.columns(len(mortgage_terms) + 1)
with cols[0]:
    st.markdown("### 🏢 Rent + Invest")
    st.metric("Portfolio Value", f"${rent_result['portfolio_value']:,.0f}")
    st.metric("Total Costs Paid", f"${rent_result['total_costs']:,.0f}")
    st.metric("Net Position", f"${rent_result['true_net']:,.0f}",
              help="Portfolio − Net Costs. Invests down payment + monthly savings vs buying.")

for i, term in enumerate(sorted(mortgage_terms)):
    r  = buy_results[term]
    rr = rent_results[term]
    with cols[i + 1]:
        st.markdown(f"### 🏡 {term}-yr Mortgage")
        st.metric(f"Home Value (yr {analysis_years})", f"${r['final_home_value']:,.0f}")
        st.metric("Net Sale Proceeds", f"${r['net_sale_proceeds']:,.0f}",
                  help="Home Value − Loan Balance − Selling Costs − Cap Gains Tax")
        st.metric("Total Costs Paid", f"${r['total_costs']:,.0f}",
                  help="All-in: down pmt + closing + mortgage + tax + ins + HOA + maintenance + PMI + water − tax savings")
        net           = r["true_net"]
        delta_vs_rent = net - rr["true_net"]
        st.metric("Net Position", f"${net:,.0f}",
                  delta=f"${delta_vs_rent:+,.0f} vs renting",
                  delta_color="normal",
                  help="Net Sale Proceeds − Total Costs (all-in including upfront)")
        st.metric("Monthly Payment (P&I)", f"${r['monthly_payment']:,.0f}")
        st.metric("Monthly Pmt + Ins + Tax + PMI", f"${r['monthly_pmt_ins_tax_pmi']:,.0f}",
                  help="P&I + Home Insurance/12 + Property Tax/12 + PMI/12 (Year 1)")

# ─── DETAILED COMPARISON TABLE ────────────────────────────────────────────────

st.header("📋 Detailed Comparison Table")

rows = []
for term in sorted(mortgage_terms):
    r  = buy_results[term]
    rr = rent_results[term]
    rows.append({
        "Scenario":                         f"Buy — {term}yr Mortgage",
        "Monthly Payment (P&I)":            f"${r['monthly_payment']:,.0f}",
        "Monthly Pmt + Ins + Tax + PMI":    f"${r['monthly_pmt_ins_tax_pmi']:,.0f}",
        "Upfront (Down Pmt + Closing)":     f"${r['upfront']:,.0f}",
        "Total Interest Paid":              f"${r['cumulative_interest']:,.0f}",
        "Tax Savings (MID + PTD)":          f"${r['tax_savings']:,.0f}",
        f"Home Value (yr {analysis_years})": f"${r['final_home_value']:,.0f}",
        "Net Sale Proceeds":                f"${r['net_sale_proceeds']:,.0f}",
        "Total Costs (all-in)":             f"${r['total_costs']:,.0f}",
        "Buy Net Position":                 f"${r['true_net']:,.0f}",
        "Rent Net Position (paired)":       f"${rr['true_net']:,.0f}",
        "Buy − Rent Delta":                 f"${r['true_net'] - rr['true_net']:+,.0f}",
    })

rows.append({
    "Scenario":                         "Rent + Invest (ref)",
    "Monthly Payment (P&I)":            "N/A",
    "Monthly Pmt + Ins + Tax + PMI":    "N/A",
    "Upfront (Down Pmt + Closing)":     f"${rent_result['upfront']:,.0f} (deposit+fees)",
    "Total Interest Paid":              "N/A",
    "Tax Savings (MID + PTD)":          "N/A",
    f"Home Value (yr {analysis_years})": "N/A",
    "Net Sale Proceeds":                f"${rent_result['portfolio_value']:,.0f} (portfolio)",
    "Total Costs (all-in)":             f"${rent_result['total_costs']:,.0f}",
    "Buy Net Position":                 "N/A",
    "Rent Net Position (paired)":       f"${rent_result['true_net']:,.0f}",
    "Buy − Rent Delta":                 "N/A",
})

df_summary = pd.DataFrame(rows).set_index("Scenario")
st.dataframe(df_summary, width="stretch")

# ─── CUMULATIVE COST CHART ────────────────────────────────────────────────────

st.header("📈 Cumulative Cost Over Time")

fig_cost = go.Figure()
for i, term in enumerate(sorted(mortgage_terms)):
    r   = buy_results[term]
    yrs = [row["year"] for row in r["yearly"]]
    fig_cost.add_trace(go.Scatter(
        x=yrs, y=[row["cumulative_cost"] for row in r["yearly"]],
        name=f"Buy {term}yr", line=dict(color=COLORS[i % len(COLORS)], width=2),
        hovertemplate="Year %{x}<br>Cumulative Cost: $%{y:,.0f}<extra></extra>",
    ))

rent_yrs = [row["year"] for row in rent_result["yearly"]]
fig_cost.add_trace(go.Scatter(
    x=rent_yrs, y=[row["cumulative_cost"] for row in rent_result["yearly"]],
    name="Rent", line=dict(color="#9b59b6", width=2, dash="dash"),
    hovertemplate="Year %{x}<br>Cumulative Cost: $%{y:,.0f}<extra></extra>",
))
fig_cost.update_layout(template=PLOTLY_TEMPLATE, xaxis_title="Year",
    yaxis_title="Cumulative Cost ($)", height=450, hovermode="x unified",
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1))
st.plotly_chart(fig_cost, width="stretch")

# ─── NET POSITION CHART ───────────────────────────────────────────────────────

st.header("💰 Net Financial Position Over Time")
st.caption(
    "Buy: Net Sale Proceeds − All Costs to date. "
    "Rent: Portfolio − Net Costs (deposit refunded). "
    "Renter invests monthly savings vs each term's Pmt + Ins + Tax + PMI."
)

fig_net = go.Figure()
for i, term in enumerate(sorted(mortgage_terms)):
    r  = buy_results[term]
    rr = rent_results[term]
    yrs = [row["year"] for row in r["yearly"]]

    buy_net_vals = []
    for row in r["yearly"]:
        hv     = row["home_value"]
        lb     = row["loan_balance"]
        cg_tax = max(0.0, hv - home_price) * cap_gains_tax_rate
        proc   = hv - lb - hv * selling_cost_pct - cg_tax
        buy_net_vals.append(proc - row["cumulative_cost"])

    rent_net_vals = [
        row["portfolio_value"] - (row["cumulative_cost"] - security_deposit)
        for row in rr["yearly"]
    ]

    fig_net.add_trace(go.Scatter(
        x=yrs, y=buy_net_vals, name=f"Buy {term}yr",
        line=dict(color=COLORS[i % len(COLORS)], width=2),
        hovertemplate="Year %{x}<br>Buy Net: $%{y:,.0f}<extra></extra>",
    ))
    fig_net.add_trace(go.Scatter(
        x=[row["year"] for row in rr["yearly"]], y=rent_net_vals,
        name=f"Rent (vs {term}yr)",
        line=dict(color=COLORS[i % len(COLORS)], width=1.5, dash="dot"),
        hovertemplate="Year %{x}<br>Rent Net: $%{y:,.0f}<extra></extra>",
    ))

fig_net.add_hline(y=0, line_dash="dot", line_color="gray", line_width=1)
fig_net.update_layout(template=PLOTLY_TEMPLATE, xaxis_title="Year",
    yaxis_title="Net Position ($)", height=500, hovermode="x unified",
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1))
st.plotly_chart(fig_net, width="stretch")

# ─── MONTHLY COST BREAKDOWN ───────────────────────────────────────────────────

st.header("📊 Monthly Cost Breakdown by Mortgage Term (Year 1)")

fig_bar = go.Figure()
categories = ["Mortgage P&I", "Property Tax", "Insurance", "HOA",
              "Maintenance", "PMI", "Utilities Delta", "Water Bill"]
for i, term in enumerate(sorted(mortgage_terms)):
    r    = buy_results[term]
    row1 = r["yearly"][0]
    vals = [
        r["monthly_payment"], row1["yr_property_tax"] / 12,
        row1["yr_insurance"] / 12, row1["yr_hoa"] / 12,
        row1["yr_maintenance"] / 12, row1["yr_pmi"] / 12,
        utilities_delta, row1["yr_water"] / 12,
    ]
    fig_bar.add_trace(go.Bar(name=f"{term}yr", x=categories, y=vals,
                             marker_color=COLORS[i % len(COLORS)]))

fig_bar.add_hline(y=monthly_rent, line_dash="dash", line_color="#9b59b6",
    annotation_text=f"Rent: ${monthly_rent:,.0f}/mo", annotation_position="top left")
fig_bar.update_layout(template=PLOTLY_TEMPLATE, barmode="group",
    yaxis_title="Monthly Cost ($)", height=420,
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1))
st.plotly_chart(fig_bar, width="stretch")

# ─── AMORTIZATION SCHEDULE ────────────────────────────────────────────────────

st.header("📑 Amortization Schedule")
selected_term = st.selectbox("Mortgage term for amortization detail", sorted(mortgage_terms))
r = buy_results[selected_term]

amort_rows = []
for row in r["yearly"]:
    amort_rows.append({
        "Year":             row["year"],
        "Home Value":       f"${row['home_value']:,.0f}",
        "Loan Balance":     f"${row['loan_balance']:,.0f}",
        "Equity":           f"${row['equity']:,.0f}",
        "Equity %":         f"{row['equity']/row['home_value']*100:.1f}%",
        "Annual Mortgage":  f"${row['yr_mortgage_payment']:,.0f}",
        "Property Tax":     f"${row['yr_property_tax']:,.0f}",
        "Insurance":        f"${row['yr_insurance']:,.0f}",
        "Maintenance":      f"${row['yr_maintenance']:,.0f}",
        "HOA":              f"${row['yr_hoa']:,.0f}",
        "PMI":              f"${row['yr_pmi']:,.0f}",
        "Water Bill":       f"${row['yr_water']:,.0f}",
        "Cumul. Cost":      f"${row['cumulative_cost']:,.0f}",
        "Tax Savings":      f"${row['cumulative_tax_savings']:,.0f}",
    })

df_amort = pd.DataFrame(amort_rows).set_index("Year")
st.dataframe(df_amort, width="stretch")

# ─── BREAK-EVEN ANALYSIS ──────────────────────────────────────────────────────

st.header("⚖️ Break-Even Analysis: Buying vs Renting")
st.caption("Year when Buy Net Position first exceeds paired Rent Net Position (renter invests monthly savings).")

breakeven_data = []
for term in sorted(mortgage_terms):
    r  = buy_results[term]
    rr = rent_results[term]
    be_yr = None
    for yr_idx, row in enumerate(r["yearly"]):
        rrow   = rr["yearly"][yr_idx]
        hv     = row["home_value"]
        lb     = row["loan_balance"]
        cg_tax = max(0.0, hv - home_price) * cap_gains_tax_rate
        proc   = hv - lb - hv * selling_cost_pct - cg_tax
        buy_net  = proc - row["cumulative_cost"]
        rent_net = rrow["portfolio_value"] - (rrow["cumulative_cost"] - security_deposit)
        if buy_net >= rent_net and be_yr is None:
            be_yr = row["year"]
    breakeven_data.append({
        "Mortgage Term":   f"{term} years",
        "Break-Even Year": be_yr if be_yr else f"> {analysis_years}",
    })

df_be = pd.DataFrame(breakeven_data).set_index("Mortgage Term")
st.table(df_be)

# ─── SENSITIVITY ANALYSIS ─────────────────────────────────────────────────────

st.header("🔬 Sensitivity: Home Appreciation Rate vs Investment Return")
st.caption(
    "Each tab = fixed holding period. Green = buying wins. Red = renting wins. "
    "**All costs included** — mortgage, tax, insurance, HOA, maintenance, PMI, utilities, water, minus tax savings (MID+PTD). "
    "Renter invests the full annual cash-flow savings vs buying. "
    "Appreciation (Y) and investment return (X) swept; all other sidebar inputs held constant."
)

SENS_HORIZONS = [10, 15, 20, 30]
appr_range = np.arange(0.0, 0.091, 0.01)   # 0%–9%
inv_range  = np.arange(0.0, 0.141, 0.01)   # 0%–14%

_amort_cache = {}
def get_amort(term):
    if term not in _amort_cache:
        _, rows = compute_amortization(principal, mortgage_rate, term)
        _amort_cache[term] = {r["year"]: r for r in rows}
    return _amort_cache[term]


def sens_matrix(horizon_yrs, mort_term):
    """
    Full-fidelity sensitivity: ALL buying costs included (no exclusions).
    Buy:  upfront + mortgage + property tax + maintenance + PMI +
          home insurance + HOA + utilities delta + water bill − tax savings (MID+PTD)
    Rent: rent + renters insurance. Delta = max(0, buyer net cost − renter cost) invested.
    Both appr (Y) and inv return (X) swept. All other sidebar values held constant.
    """
    amort_by_yr    = get_amort(mort_term)
    monthly_pmt    = list(amort_by_yr.values())[0]["monthly_payment"]
    buying_upfront = down_payment + home_price * closing_cost_buy_pct
    sec_dep        = security_deposit
    matrix         = np.zeros((len(appr_range), len(inv_range)))

    for i, appr in enumerate(appr_range):
        for j, inv in enumerate(inv_range):

            # ── BUY: full cost simulation ─────────────────────────────────────
            hv        = home_price
            total_buy = buying_upfront      # upfront: down pmt + closing costs
            loan_bal  = 0.0

            for yr in range(1, horizon_yrs + 1):
                hv        *= (1 + appr)
                inf_f      = (1 + inflation_rate) ** (yr - 1)

                if yr <= mort_term:
                    row      = amort_by_yr[yr]
                    yr_int   = row["yr_interest"]
                    loan_bal = row["balance"]
                    yr_mort  = monthly_pmt * 12
                    pmi_yr   = principal * pmi_rate if loan_bal > 0.80 * home_price else 0.0
                else:
                    yr_int   = 0.0
                    loan_bal = 0.0
                    yr_mort  = 0.0
                    pmi_yr   = 0.0

                yr_prop_tax = hv * property_tax_rate
                yr_ins      = home_insurance_annual * inf_f
                yr_hoa      = hoa_monthly * 12 * inf_f
                yr_util     = utilities_delta * 12 * inf_f
                yr_water    = water_bill_monthly * 12 * inf_f
                yr_maint    = hv * maintenance_pct
                tax_sav     = _tax_saving(yr_int, yr_prop_tax, yr <= mort_term)

                total_buy  += (yr_mort + yr_prop_tax + yr_ins + yr_hoa +
                               yr_maint + pmi_yr + yr_util + yr_water - tax_sav)

            sell_proc = (hv - loan_bal - hv * selling_cost_pct
                         - max(0.0, hv - home_price) * cap_gains_tax_rate)
            buy_net = sell_proc - total_buy

            # ── RENT: invest down payment + annual savings vs buying ──────────
            port       = buying_upfront
            total_rent = sec_dep + closing_cost_rent
            rent_mo    = monthly_rent
            hv_r       = home_price

            for yr in range(1, horizon_yrs + 1):
                hv_r  *= (1 + appr)
                inf_f  = (1 + inflation_rate) ** (yr - 1)

                # Full buyer net cost this year (all expenses, net of tax savings)
                if yr <= mort_term:
                    row_r    = amort_by_yr[yr]
                    yr_int_r = row_r["yr_interest"]
                    lb_r     = row_r["balance"]
                    a_mort   = monthly_pmt * 12
                    a_pmi    = principal * pmi_rate if lb_r > 0.80 * home_price else 0.0
                else:
                    yr_int_r = 0.0
                    a_mort   = 0.0
                    a_pmi    = 0.0

                a_prop_tax      = hv_r * property_tax_rate
                a_ins           = home_insurance_annual * inf_f
                a_hoa           = hoa_monthly * 12 * inf_f
                a_util          = utilities_delta * 12 * inf_f
                a_water         = water_bill_monthly * 12 * inf_f
                a_maint         = hv_r * maintenance_pct
                a_tax_sav       = _tax_saving(yr_int_r, a_prop_tax, yr <= mort_term)

                a_buy_net_cost  = (a_mort + a_prop_tax + a_ins + a_hoa +
                                   a_maint + a_pmi + a_util + a_water - a_tax_sav)

                # Renter's full annual cost
                a_rent_cost     = rent_mo * 12 + renters_insurance_annual * inf_f

                # Renter invests the cash-flow savings
                annual_delta    = max(0.0, a_buy_net_cost - a_rent_cost)

                total_rent     += a_rent_cost
                port            = port * (1 + inv) + annual_delta
                rent_mo        *= (1 + rent_increase_annual)

            rent_net      = port - (total_rent - sec_dep)
            matrix[i, j]  = buy_net - rent_net

    return matrix, monthly_pmt


tabs = st.tabs([
    f"{'✅' if h == analysis_years else '⏳'} {h}-Year Horizon"
    for h in SENS_HORIZONS
])

for tab, horizon in zip(tabs, SENS_HORIZONS):
    with tab:
        eligible  = [t for t in sorted(mortgage_terms) if t <= horizon]
        sens_term = eligible[0] if eligible else sorted(mortgage_terms)[0]

        mat, mpmt = sens_matrix(horizon, sens_term)

        fig_heat = go.Figure(data=go.Heatmap(
            z=mat,
            x=[f"{v*100:.0f}%" for v in inv_range],
            y=[f"{v*100:.0f}%" for v in appr_range],
            colorscale="RdYlGn", zmid=0,
            text=[[f"${v:,.0f}" for v in row] for row in mat],
            texttemplate="%{text}", textfont={"size": 9},
            hovertemplate=(
                "Home Appreciation: %{y}<br>"
                "Investment Return: %{x}<br>"
                "Buy − Rent: $%{z:,.0f}<extra></extra>"
            ),
        ))
        fig_heat.update_layout(
            template=PLOTLY_TEMPLATE,
            xaxis_title="Alternative Investment Return (if renting)",
            yaxis_title="Home Appreciation Rate",
            title=(f"{horizon}-Year Horizon | {sens_term}-yr Mortgage | "
                   f"Buy − Rent Net Position  •  Green = Buying Wins"),
            height=520,
        )
        st.plotly_chart(fig_heat, width="stretch")

        # Info bar: reference delta at sidebar values
        yr1_home     = home_price * (1 + home_appreciation)
        yr1_pmi_mo   = (principal * pmi_rate / 12) if down_payment_pct < 0.20 else 0.0
        buy_mo_cost  = (mpmt
                        + home_insurance_annual / 12
                        + yr1_home * property_tax_rate / 12
                        + yr1_pmi_mo)
        delta_mo     = max(0.0, buy_mo_cost - monthly_rent)
        # Full year-1 buyer monthly cost (all-in, net of tax savings)
        yr1_home      = home_price * (1 + home_appreciation)
        yr1_pmi_mo    = (principal * pmi_rate / 12) if down_payment_pct < 0.20 else 0.0
        yr1_int       = buy_results[sens_term]["yearly"][0]["yr_mortgage_payment"] - (buy_results[sens_term]["monthly_payment"] * 12 - buy_results[sens_term]["yearly"][0]["yr_mortgage_payment"]) if False else buy_results[sens_term]["cumulative_interest"] / max(1, analysis_years) / 12
        yr1_prop_tax  = yr1_home * property_tax_rate
        yr1_tax_sav   = _tax_saving(
            buy_results[sens_term]["yearly"][0]["cumulative_interest"],   # rough yr1 interest
            yr1_prop_tax, True) / 12
        buy_mo_all_in = (mpmt
                         + home_insurance_annual / 12
                         + yr1_prop_tax / 12
                         + yr1_pmi_mo
                         + hoa_monthly
                         + maintenance_pct * yr1_home / 12
                         + utilities_delta
                         + water_bill_monthly
                         - yr1_tax_sav)
        delta_mo_full = max(0.0, buy_mo_all_in - monthly_rent - renters_insurance_annual / 12)
        st.info(
            f"**{sens_term}-yr mortgage** at sidebar values (Year 1) → "
            f"Full buyer monthly net cost: **${buy_mo_all_in:,.0f}** "
            f"(P&I ${mpmt:,.0f} + Tax ${yr1_prop_tax/12:,.0f} + Ins ${home_insurance_annual/12:,.0f} "
            f"+ HOA ${hoa_monthly:,.0f} + Maint ${maintenance_pct*yr1_home/12:,.0f} "
            f"+ PMI ${yr1_pmi_mo:,.0f} + Util ${utilities_delta:,.0f} + Water ${water_bill_monthly:,.0f} "
            f"− Tax savings ${yr1_tax_sav:,.0f}) "
            f"vs Renter **${monthly_rent + renters_insurance_annual/12:,.0f}** → "
            f"Renter invests **${delta_mo_full:,.0f}/mo** savings."
        )

# ─── FOOTER ──────────────────────────────────────────────────────────────────

st.divider()

footer_col1, footer_col2 = st.columns([2, 1])
with footer_col1:
    st.markdown(
        '<p style="color:#6b7280; font-size:0.75rem; margin:0;">'
        'Brought to you by Mohammad Omar Faruk Murad</p>',
        unsafe_allow_html=True,
    )
with footer_col2:
    st.caption(
        "⚠️ Educational tool only. Consult a financial advisor before real estate decisions."
    )
