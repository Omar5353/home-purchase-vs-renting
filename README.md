# 🏠 Home Purchase vs Renting Calculator

Streamlit app comparing the true long-term financial cost of buying vs renting across multiple mortgage terms.

## Features

- **Side-by-side comparison**: 5, 10, 15, 20, 30-year mortgages vs renting + investing
- **Full cost modeling**:
  - Buying: mortgage P&I, property tax, insurance, HOA, maintenance, PMI, closing costs, selling costs, capital gains tax, mortgage interest deduction
  - Renting: rent (with annual increases), renters insurance, security deposit, broker fees; down payment invested in market
- **Charts**: cumulative costs, net financial position, monthly payment breakdown, amortization schedule
- **Break-even analysis**: year buying surpasses renting
- **Sensitivity heatmap**: home appreciation rate vs investment return

## Run Locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Deploy to Streamlit Cloud

1. Push repo to GitHub
2. Go to [share.streamlit.io](https://share.streamlit.io)
3. Connect repo → select `app.py`
4. Deploy

## Key Assumptions to Tune

| Input | Where |
|-------|-------|
| Home price, down payment, mortgage rate | Sidebar → Home Purchase |
| Property tax, HOA, maintenance % | Sidebar → Buying Costs |
| Alternative investment return | Sidebar → General |
| Rent amount, annual increase | Sidebar → Renting |
| Selling costs, cap gains tax | Sidebar → Selling Costs |
