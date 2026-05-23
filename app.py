import streamlit as st
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

st.set_page_config(
    page_title="Buy vs Rent Calculator",
    page_icon="🏠",
    layout="wide",
)

st.title("🏠 Home Purchase vs Renting — Long-Term Investment Comparison")
st.markdown("*Compare the true financial cost of buying vs renting across multiple mortgage terms.*")

# ─── SIDEBAR INPUTS ───────────────────────────────────────────────────────────

st.sidebar.header("📋 General Assumptions")

analysis_years = st.sidebar.slider("Analysis horizon (years)", 5, 40, 30)
inflation_rate = st.sidebar.number_input("Annual inflation rate (%)", 0.0, 10.0, 3.0, 0.1) / 100
investment_return = st.sidebar.number_input(
    "Alternative investment return (% /yr, if renting)",
    0.0, 20.0, 7.0, 0.1,
    help="Expected annual return if down payment & savings invested in stocks/index funds instead."
) / 100

st.sidebar.header("🏡 Home Purchase Inputs")

home_price = st.sidebar.number_input("Home price ($)", 50_000, 5_000_000, 400_000, 5_000)
down_payment_pct = st.sidebar.number_input("Down payment (%)", 0.0, 100.0, 20.0, 0.5) / 100
mortgage_rate = st.sidebar.number_input("Mortgage interest rate (% /yr)", 1.0, 15.0, 6.75, 0.05) / 100
mortgage_terms = st.sidebar.multiselect(
    "Mortgage terms to compare (years)",
    [5, 10, 15, 20, 30],
    default=[15, 20, 30],
)

st.sidebar.subheader("Buying Costs")
closing_cost_buy_pct = st.sidebar.number_input("Closing costs — buy (%)", 0.0, 10.0, 3.0, 0.1,
    help="Typical 2–5% of home price.") / 100
property_tax_rate = st.sidebar.number_input("Property tax rate (% /yr)", 0.0, 5.0, 1.2, 0.05) / 100
home_insurance_annual = st.sidebar.number_input("Home insurance ($/yr)", 0, 20_000, 1_500, 100)
hoa_monthly = st.sidebar.number_input("HOA fee ($/mo)", 0, 2_000, 0, 25)
maintenance_pct = st.sidebar.number_input(
    "Maintenance & repairs (% of home value /yr)", 0.0, 5.0, 1.0, 0.1,
    help="Rule of thumb: 1–2% per year.") / 100
pmi_rate = st.sidebar.number_input(
    "PMI rate (% /yr, if down < 20%)", 0.0, 3.0, 0.5, 0.05,
    help="Only applies until equity ≥ 20%.") / 100

st.sidebar.subheader("Selling Costs (end of horizon)")
selling_cost_pct = st.sidebar.number_input("Selling costs / agent commission (%)", 0.0, 10.0, 6.0, 0.1) / 100
home_appreciation = st.sidebar.number_input("Home appreciation rate (% /yr)", -5.0, 15.0, 3.5, 0.1) / 100
cap_gains_tax_rate = st.sidebar.number_input(
    "Capital gains tax rate on home sale (%)", 0.0, 40.0, 0.0, 0.5,
    help="Federal exclusion: $250k single / $500k married. Set 0 if under exclusion.") / 100

st.sidebar.subheader("Tax Benefits")
marginal_tax_rate = st.sidebar.number_input("Marginal income tax rate (%)", 0.0, 50.0, 22.0, 1.0,
    help="Used to compute mortgage interest deduction.") / 100
itemize_deductions = st.sidebar.checkbox("Itemize deductions (mortgage interest)?", value=True)
standard_deduction = st.sidebar.number_input("Standard deduction ($)", 0, 100_000, 29_200, 100,
    help="2024 standard deduction: $14,600 single / $29,200 married.")

st.sidebar.header("🏢 Renting Inputs")

monthly_rent = st.sidebar.number_input("Monthly rent ($)", 100, 20_000, 2_000, 50)
rent_increase_annual = st.sidebar.number_input("Annual rent increase (%)", 0.0, 15.0, 3.0, 0.1) / 100
renters_insurance_annual = st.sidebar.number_input("Renters insurance ($/yr)", 0, 5_000, 200, 50)
security_deposit_months = st.sidebar.number_input("Security deposit (months of rent)", 0.0, 3.0, 1.0, 0.5)
closing_cost_rent = st.sidebar.number_input(
    "Move-in costs: broker fee + misc ($)", 0, 10_000, 0, 100,
    help="First month + last month already captured via deposit.")
utilities_delta = st.sidebar.number_input(
    "Extra utilities vs renting ($/mo, + = buying costs more)", -500, 2000, 150, 25,
    help="Homeowners typically pay more utilities (water, trash, etc.).")

# ─── CALCULATION ENGINE ───────────────────────────────────────────────────────

down_payment = home_price * down_payment_pct


def compute_amortization(principal, annual_rate, term_years):
    """Return monthly payment and (year, balance, interest_paid, principal_paid) arrays."""
    n = term_years * 12
    r = annual_rate / 12
    if r == 0:
        monthly = principal / n
    else:
        monthly = principal * r * (1 + r) ** n / ((1 + r) ** n - 1)
    balance = principal
    yearly = []
    for yr in range(1, term_years + 1):
        yr_interest = 0
        yr_principal = 0
        for _ in range(12):
            interest = balance * r
            princ = monthly - interest
            balance -= princ
            yr_interest += interest
            yr_principal += princ
        balance = max(balance, 0)
        yearly.append({
            "year": yr,
            "balance": balance,
            "yr_interest": yr_interest,
            "yr_principal": yr_principal,
            "monthly_payment": monthly,
        })
    return monthly, yearly


def simulate_buying(term_years, analysis_years):
    principal = home_price - down_payment
    monthly_payment, amort = compute_amortization(principal, mortgage_rate, term_years)

    # Build yearly lookup
    amort_by_year = {row["year"]: row for row in amort}

    cumulative_cost = 0
    # Upfront
    upfront = down_payment + home_price * closing_cost_buy_pct
    cumulative_cost += upfront

    equity_buildup = down_payment  # starts with down payment equity
    home_value = home_price

    yearly_results = []
    cumulative_interest = 0
    cumulative_tax_savings = 0

    for yr in range(1, analysis_years + 1):
        home_value *= (1 + home_appreciation)

        # Mortgage
        if yr <= term_years:
            row = amort_by_year[yr]
            yr_interest = row["yr_interest"]
            yr_mortgage = monthly_payment * 12
            loan_balance = row["balance"]
            # PMI: only if equity < 20%
            equity_pct = 1 - (loan_balance / home_price)
            pmi_cost = principal * pmi_rate if equity_pct < 0.20 else 0
        else:
            yr_interest = 0
            yr_mortgage = 0
            loan_balance = 0
            pmi_cost = 0

        # Property costs (inflation-adjusted after year 1)
        yr_property_tax = home_value * property_tax_rate
        yr_insurance = home_insurance_annual * (1 + inflation_rate) ** (yr - 1)
        yr_hoa = hoa_monthly * 12 * (1 + inflation_rate) ** (yr - 1)
        yr_maintenance = home_value * maintenance_pct
        yr_utilities = utilities_delta * 12 * (1 + inflation_rate) ** (yr - 1)

        # Tax savings from mortgage interest deduction
        if itemize_deductions and yr <= term_years:
            deductible_interest = max(0, yr_interest + yr_property_tax - standard_deduction)
            tax_saving = deductible_interest * marginal_tax_rate
        else:
            tax_saving = 0
        cumulative_tax_savings += tax_saving

        yr_total_cost = (
            yr_mortgage + yr_property_tax + yr_insurance +
            yr_hoa + yr_maintenance + pmi_cost + yr_utilities - tax_saving
        )
        cumulative_cost += yr_total_cost
        cumulative_interest += yr_interest

        equity = home_value - loan_balance
        net_worth_from_home = equity

        yearly_results.append({
            "year": yr,
            "home_value": home_value,
            "loan_balance": loan_balance,
            "equity": equity,
            "cumulative_cost": cumulative_cost,
            "cumulative_interest": cumulative_interest,
            "cumulative_tax_savings": cumulative_tax_savings,
            "yr_mortgage_payment": yr_mortgage,
            "yr_property_tax": yr_property_tax,
            "yr_insurance": yr_insurance,
            "yr_maintenance": yr_maintenance,
            "yr_hoa": yr_hoa,
            "yr_pmi": pmi_cost,
            "net_worth_from_home": net_worth_from_home,
        })

    # Final sale
    final_home_value = yearly_results[-1]["home_value"]
    final_loan_balance = yearly_results[-1]["loan_balance"]
    selling_costs = final_home_value * selling_cost_pct
    capital_gain = max(0, final_home_value - home_price)
    cap_gains_tax = capital_gain * cap_gains_tax_rate
    net_sale_proceeds = final_home_value - final_loan_balance - selling_costs - cap_gains_tax

    total_out_of_pocket = cumulative_cost
    net_financial_position = net_sale_proceeds - (cumulative_cost - down_payment)
    # True net: proceeds minus all non-equity costs paid over time
    non_equity_costs = cumulative_cost - upfront  # yearly running costs
    true_net = net_sale_proceeds - non_equity_costs

    return {
        "term": term_years,
        "monthly_payment": monthly_payment,
        "upfront": upfront,
        "total_costs": cumulative_cost,
        "net_sale_proceeds": net_sale_proceeds,
        "final_equity": yearly_results[-1]["equity"],
        "final_home_value": final_home_value,
        "cumulative_interest": yearly_results[-1]["cumulative_interest"],
        "tax_savings": yearly_results[-1]["cumulative_tax_savings"],
        "true_net": true_net,
        "yearly": yearly_results,
    }


def simulate_renting(analysis_years, buying_upfront):
    """
    Simulate renting. Invest the down payment + closing costs (= buying_upfront)
    and any monthly savings vs the most expensive buy scenario.
    """
    cumulative_cost = 0
    # Upfront: security deposit + broker fee (deposit returned at end)
    upfront_rent = monthly_rent * security_deposit_months + closing_cost_rent
    cumulative_cost += upfront_rent

    portfolio_value = buying_upfront  # invest what would have been used for down payment
    monthly_rent_cur = monthly_rent

    yearly_results = []
    for yr in range(1, analysis_years + 1):
        # Rent costs this year
        yr_rent = monthly_rent_cur * 12
        yr_insurance = renters_insurance_annual * (1 + inflation_rate) ** (yr - 1)
        yr_total_cost = yr_rent + yr_insurance

        cumulative_cost += yr_total_cost

        # Portfolio compounds
        portfolio_value *= (1 + investment_return)

        yearly_results.append({
            "year": yr,
            "cumulative_cost": cumulative_cost,
            "portfolio_value": portfolio_value,
            "yr_rent": yr_rent,
            "yr_insurance": yr_insurance,
            "monthly_rent": monthly_rent_cur,
        })

        monthly_rent_cur *= (1 + rent_increase_annual)

    # Return security deposit at end
    net_financial_position = portfolio_value - (cumulative_cost - monthly_rent * security_deposit_months)

    return {
        "total_costs": cumulative_cost,
        "portfolio_value": portfolio_value,
        "upfront": upfront_rent,
        "true_net": portfolio_value - (cumulative_cost - monthly_rent * security_deposit_months),
        "yearly": yearly_results,
    }


# ─── RUN SIMULATIONS ──────────────────────────────────────────────────────────

if not mortgage_terms:
    st.warning("Select at least one mortgage term in the sidebar.")
    st.stop()

buy_results = {}
for term in sorted(mortgage_terms):
    buy_results[term] = simulate_buying(term, analysis_years)

# Renting: invest the largest upfront buying cost as baseline
max_upfront = max(r["upfront"] for r in buy_results.values())
rent_result = simulate_renting(analysis_years, max_upfront)

# ─── SUMMARY CARDS ────────────────────────────────────────────────────────────

st.header(f"📊 Summary at Year {analysis_years}")

cols = st.columns(len(mortgage_terms) + 1)

with cols[0]:
    st.metric("🏢 Renting — Portfolio Value", f"${rent_result['portfolio_value']:,.0f}")
    st.metric("Total Rent Paid", f"${rent_result['total_costs']:,.0f}")
    st.metric("Net Position (portfolio - costs)", f"${rent_result['true_net']:,.0f}")

for i, term in enumerate(sorted(mortgage_terms)):
    r = buy_results[term]
    with cols[i + 1]:
        label = f"🏡 {term}-yr Mortgage"
        st.metric(label + " — Home Value", f"${r['final_home_value']:,.0f}")
        st.metric("Net Sale Proceeds", f"${r['net_sale_proceeds']:,.0f}")
        st.metric("Total Costs Paid", f"${r['total_costs']:,.0f}")
        net = r["true_net"]
        delta_vs_rent = net - rent_result["true_net"]
        st.metric(
            "Net Position (proceeds - costs)",
            f"${net:,.0f}",
            delta=f"${delta_vs_rent:+,.0f} vs renting",
            delta_color="normal",
        )
        st.metric("Monthly Payment", f"${r['monthly_payment']:,.0f}")

# ─── SIDE-BY-SIDE COMPARISON TABLE ───────────────────────────────────────────

st.header("📋 Detailed Comparison Table")

rows = []
for term in sorted(mortgage_terms):
    r = buy_results[term]
    rows.append({
        "Scenario": f"Buy — {term}yr Mortgage",
        "Monthly Payment": f"${r['monthly_payment']:,.0f}",
        "Upfront Cost": f"${r['upfront']:,.0f}",
        "Total Interest Paid": f"${r['cumulative_interest']:,.0f}",
        "Tax Savings": f"${r['tax_savings']:,.0f}",
        f"Home Value (yr {analysis_years})": f"${r['final_home_value']:,.0f}",
        "Net Sale Proceeds": f"${r['net_sale_proceeds']:,.0f}",
        "Total Costs": f"${r['total_costs']:,.0f}",
        "Net Position": f"${r['true_net']:,.0f}",
    })

rows.append({
    "Scenario": "Rent + Invest",
    "Monthly Payment": f"${monthly_rent:,.0f} (start)",
    "Upfront Cost": f"${rent_result['upfront']:,.0f}",
    "Total Interest Paid": "N/A",
    "Tax Savings": "N/A",
    f"Home Value (yr {analysis_years})": "N/A",
    "Net Sale Proceeds": "N/A",
    "Total Costs": f"${rent_result['total_costs']:,.0f}",
    "Net Position": f"${rent_result['true_net']:,.0f}",
})

df_summary = pd.DataFrame(rows).set_index("Scenario")
st.dataframe(df_summary, use_container_width=True)

# ─── CUMULATIVE COST CHART ────────────────────────────────────────────────────

st.header("📈 Cumulative Cost Over Time")

fig_cost = go.Figure()
colors = ["#e74c3c", "#e67e22", "#f1c40f", "#2ecc71", "#3498db"]

for i, term in enumerate(sorted(mortgage_terms)):
    r = buy_results[term]
    yrs = [row["year"] for row in r["yearly"]]
    costs = [row["cumulative_cost"] for row in r["yearly"]]
    fig_cost.add_trace(go.Scatter(
        x=yrs, y=costs, name=f"Buy {term}yr",
        line=dict(color=colors[i % len(colors)], width=2),
        hovertemplate="Year %{x}<br>Cumulative Cost: $%{y:,.0f}<extra></extra>",
    ))

rent_yrs = [row["year"] for row in rent_result["yearly"]]
rent_costs = [row["cumulative_cost"] for row in rent_result["yearly"]]
fig_cost.add_trace(go.Scatter(
    x=rent_yrs, y=rent_costs, name="Rent",
    line=dict(color="#9b59b6", width=2, dash="dash"),
    hovertemplate="Year %{x}<br>Cumulative Cost: $%{y:,.0f}<extra></extra>",
))

fig_cost.update_layout(
    xaxis_title="Year", yaxis_title="Cumulative Cost ($)",
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    height=450, hovermode="x unified",
)
st.plotly_chart(fig_cost, use_container_width=True)

# ─── NET WORTH / EQUITY CHART ─────────────────────────────────────────────────

st.header("💰 Net Financial Position Over Time")
st.caption("Buying: home equity (after estimated selling costs). Renting: portfolio value minus cumulative costs.")

fig_net = go.Figure()

for i, term in enumerate(sorted(mortgage_terms)):
    r = buy_results[term]
    yrs = [row["year"] for row in r["yearly"]]
    # Equity minus selling cost proxy each year
    net_vals = []
    for row in r["yearly"]:
        yr_sell_cost = row["home_value"] * selling_cost_pct
        net_vals.append(row["equity"] - yr_sell_cost)
    fig_net.add_trace(go.Scatter(
        x=yrs, y=net_vals, name=f"Buy {term}yr — Net Equity",
        line=dict(color=colors[i % len(colors)], width=2),
        hovertemplate="Year %{x}<br>Net Equity: $%{y:,.0f}<extra></extra>",
    ))

rent_net = [row["portfolio_value"] for row in rent_result["yearly"]]
fig_net.add_trace(go.Scatter(
    x=rent_yrs, y=rent_net, name="Rent — Portfolio Value",
    line=dict(color="#9b59b6", width=2, dash="dash"),
    hovertemplate="Year %{x}<br>Portfolio: $%{y:,.0f}<extra></extra>",
))

fig_net.update_layout(
    xaxis_title="Year", yaxis_title="Net Financial Position ($)",
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    height=450, hovermode="x unified",
)
st.plotly_chart(fig_net, use_container_width=True)

# ─── MONTHLY PAYMENT BREAKDOWN ────────────────────────────────────────────────

st.header("📊 Monthly Cost Breakdown by Mortgage Term (Year 1)")

fig_bar = go.Figure()

categories = ["Mortgage P&I", "Property Tax", "Insurance", "HOA", "Maintenance", "PMI", "Utilities Delta"]

for term in sorted(mortgage_terms):
    r = buy_results[term]
    row1 = r["yearly"][0]
    vals = [
        r["monthly_payment"],
        row1["yr_property_tax"] / 12,
        row1["yr_insurance"] / 12,
        row1["yr_hoa"] / 12,
        row1["yr_maintenance"] / 12,
        row1["yr_pmi"] / 12,
        utilities_delta,
    ]
    fig_bar.add_trace(go.Bar(name=f"{term}yr", x=categories, y=vals))

fig_bar.add_hline(
    y=monthly_rent, line_dash="dash", line_color="purple",
    annotation_text=f"Rent: ${monthly_rent:,.0f}/mo", annotation_position="top left"
)

fig_bar.update_layout(
    barmode="group", yaxis_title="Monthly Cost ($)",
    height=400,
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
)
st.plotly_chart(fig_bar, use_container_width=True)

# ─── AMORTIZATION TABLE ───────────────────────────────────────────────────────

st.header("📑 Amortization Schedule")

selected_term = st.selectbox("Mortgage term for amortization detail", sorted(mortgage_terms))
r = buy_results[selected_term]

amort_rows = []
for row in r["yearly"]:
    amort_rows.append({
        "Year": row["year"],
        "Home Value": f"${row['home_value']:,.0f}",
        "Loan Balance": f"${row['loan_balance']:,.0f}",
        "Equity": f"${row['equity']:,.0f}",
        "Equity %": f"{(row['equity']/row['home_value']*100):.1f}%",
        "Annual Mortgage Payment": f"${row['yr_mortgage_payment']:,.0f}",
        "Annual Interest": f"${row['yr_mortgage_payment'] - (0 if row['year'] > selected_term else (row['yr_mortgage_payment'] - row['yr_mortgage_payment'])):.0f}",
        "Property Tax": f"${row['yr_property_tax']:,.0f}",
        "Insurance": f"${row['yr_insurance']:,.0f}",
        "Maintenance": f"${row['yr_maintenance']:,.0f}",
        "HOA": f"${row['yr_hoa']:,.0f}",
        "PMI": f"${row['yr_pmi']:,.0f}",
        "Cumulative Cost": f"${row['cumulative_cost']:,.0f}",
    })

df_amort = pd.DataFrame(amort_rows).set_index("Year")
st.dataframe(df_amort, use_container_width=True)

# ─── BREAK-EVEN ANALYSIS ──────────────────────────────────────────────────────

st.header("⚖️ Break-Even Analysis: Buying vs Renting")

breakeven_data = []
for term in sorted(mortgage_terms):
    r = buy_results[term]
    breakeven_yr = None
    for yr_idx, row in enumerate(r["yearly"]):
        rent_row = rent_result["yearly"][yr_idx]
        buy_net = row["equity"] - row["home_value"] * selling_cost_pct
        rent_net = rent_row["portfolio_value"]
        if buy_net >= rent_net and breakeven_yr is None:
            breakeven_yr = row["year"]
    breakeven_data.append({
        "Mortgage Term": f"{term} years",
        "Break-Even Year": breakeven_yr if breakeven_yr else f"> {analysis_years}",
    })

df_be = pd.DataFrame(breakeven_data).set_index("Mortgage Term")
st.table(df_be)

# ─── SENSITIVITY ANALYSIS ─────────────────────────────────────────────────────

st.header("🔬 Sensitivity: Home Appreciation Rate vs Investment Return")
st.caption("Net position of buying minus renting. Green = buying wins, Red = renting wins.")

appr_range = np.arange(0, 0.081, 0.01)
inv_range = np.arange(0, 0.131, 0.01)

# Use first selected term for sensitivity
sens_term = sorted(mortgage_terms)[0]
matrix = np.zeros((len(appr_range), len(inv_range)))

for i, appr in enumerate(appr_range):
    for j, inv in enumerate(inv_range):
        # Recompute buy net with this appreciation
        hv = home_price
        buy_eq = down_payment
        total_buy_cost = down_payment + home_price * closing_cost_buy_pct
        _, amort_s = compute_amortization(home_price - down_payment, mortgage_rate, sens_term)
        amort_by_yr = {row["year"]: row for row in amort_s}
        for yr in range(1, analysis_years + 1):
            hv *= (1 + appr)
            if yr <= sens_term:
                loan_bal = amort_by_yr[yr]["balance"]
                total_buy_cost += amort_by_yr[yr]["yr_interest"] + amort_by_yr[yr]["yr_principal"]
            else:
                loan_bal = 0
            total_buy_cost += hv * (property_tax_rate + maintenance_pct)
        sell_net = hv - loan_bal - hv * selling_cost_pct - max(0, hv - home_price) * cap_gains_tax_rate
        buy_true_net = sell_net - (total_buy_cost - (down_payment + home_price * closing_cost_buy_pct))

        # Recompute rent net with this investment return
        port = max_upfront
        total_rent_cost = monthly_rent * security_deposit_months + closing_cost_rent
        rent_mo = monthly_rent
        for yr in range(1, analysis_years + 1):
            total_rent_cost += rent_mo * 12 + renters_insurance_annual
            port *= (1 + inv)
            rent_mo *= (1 + rent_increase_annual)
        rent_true_net = port - (total_rent_cost - monthly_rent * security_deposit_months)

        matrix[i, j] = buy_true_net - rent_true_net

fig_heat = go.Figure(data=go.Heatmap(
    z=matrix,
    x=[f"{v*100:.0f}%" for v in inv_range],
    y=[f"{v*100:.0f}%" for v in appr_range],
    colorscale="RdYlGn",
    zmid=0,
    text=[[f"${v:,.0f}" for v in row] for row in matrix],
    texttemplate="%{text}",
    textfont={"size": 9},
    hovertemplate="Appreciation: %{y}<br>Inv Return: %{x}<br>Buy - Rent: $%{z:,.0f}<extra></extra>",
))
fig_heat.update_layout(
    xaxis_title="Alternative Investment Return",
    yaxis_title="Home Appreciation Rate",
    title=f"Buy ({sens_term}yr) minus Rent Net Position — Green = Buying Wins",
    height=500,
)
st.plotly_chart(fig_heat, use_container_width=True)

# ─── FOOTER ──────────────────────────────────────────────────────────────────

st.divider()
st.caption(
    "⚠️ **Disclaimer:** This tool is for educational purposes only. "
    "Consult a financial advisor before making real estate decisions. "
    "Results depend heavily on local market conditions, tax situations, and assumptions."
)
st.caption("Built with Streamlit & Plotly | Omar Murad")
