"""Streamlit FinOps dashboard entry point.

Run with:
    uv run streamlit run src/finops_dashboard/dashboard/app.py
"""

import logging
from datetime import date, timedelta

import streamlit as st

from finops_dashboard.config import load_accounts
from finops_dashboard.dashboard.charts import (
    last_week_pie_chart,
    monthly_overview_chart,
    service_breakdown_chart,
    weekly_overview_chart,
)
from finops_dashboard.dashboard.data import (
    get_last_sync_times,
    get_monthly_totals,
    get_resource_detail,
    get_service_breakdown,
    get_usage_type_breakdown,
    get_weekly_totals,
)

logger = logging.getLogger(__name__)

st.set_page_config(page_title="FinOps Dashboard", layout="wide")


@st.cache_data(ttl=300)
def _load_accounts():
    return load_accounts()


def _sidebar(accounts) -> tuple[list, date, date]:
    """Render the sidebar and return selected accounts and date range."""
    st.sidebar.title("FinOps Dashboard")
    st.sidebar.markdown("---")

    account_names = [a.name for a in accounts]
    selected_names = st.sidebar.multiselect("Accounts", account_names, default=account_names)
    selected = [a for a in accounts if a.name in selected_names]

    st.sidebar.markdown("---")
    st.sidebar.subheader("Date Range")
    end_date = date.today()
    start_date = st.sidebar.date_input("From", value=end_date - timedelta(days=90))
    end_date = st.sidebar.date_input("To", value=end_date)

    st.sidebar.markdown("---")
    st.sidebar.subheader("Last Sync")
    sync_times = get_last_sync_times(accounts)
    for account in accounts:
        ts = sync_times.get(account.name)
        label = ts[:19].replace("T", " ") if ts else "never"
        color = "green" if ts else "red"
        st.sidebar.markdown(f":{color}[{account.name}]: {label}")

    return selected, start_date, end_date


def _last_week_tab(selected_accounts) -> None:
    """Last week overview: one sub-tab per account, each showing a service pie chart."""
    st.header("Last Week Overview")

    today = date.today()
    week_start = (today - timedelta(days=today.weekday() + 7)).isoformat()
    week_end = (today - timedelta(days=today.weekday())).isoformat()
    st.caption(f"Week of {week_start} to {week_end}")

    if not selected_accounts:
        st.warning("Select at least one account in the sidebar.")
        return

    account_tabs = st.tabs([a.name for a in selected_accounts])
    for account, tab in zip(selected_accounts, account_tabs, strict=True):
        with tab:
            svc_df = get_service_breakdown(account, week_start, week_end)
            st.plotly_chart(last_week_pie_chart(svc_df, account.name), key=f"lastweek_pie_{account.name}")

            if not svc_df.empty:
                total = svc_df["blended_cost"].sum()
                st.metric("Total (blended)", f"${total:,.2f}")

                selected_service = st.selectbox(
                    "Drill down into service",
                    options=svc_df["service"].tolist(),
                    key=f"lastweek_svc_{account.name}",
                )
                if selected_service:
                    _render_drill_down(
                        account, week_start, week_end, selected_service, key_prefix=f"lastweek_{account.name}"
                    )


def _weekly_tab(selected_accounts, start: str, end: str) -> None:
    st.header("Weekly Cost Overview")

    df = get_weekly_totals(selected_accounts, start, end)
    st.plotly_chart(weekly_overview_chart(df), key="weekly_overview")

    st.markdown("---")
    st.subheader("Service Breakdown by Account")
    for account in selected_accounts:
        with st.expander(account.name):
            svc_df = get_service_breakdown(account, start, end)
            st.plotly_chart(service_breakdown_chart(svc_df, account.name), key=f"weekly_svc_bar_{account.name}")

            if not svc_df.empty:
                selected_service = st.selectbox(
                    "Drill down into service",
                    options=svc_df["service"].tolist(),
                    key=f"weekly_svc_{account.name}",
                )
                if selected_service:
                    _render_drill_down(account, start, end, selected_service, key_prefix=f"weekly_{account.name}")


def _monthly_tab(selected_accounts, start: str, end: str) -> None:
    st.header("Monthly Cost Overview (MTD)")

    df = get_monthly_totals(selected_accounts, start, end)
    st.plotly_chart(monthly_overview_chart(df), key="monthly_overview")

    st.markdown("---")
    st.subheader("Service Breakdown by Account")
    for account in selected_accounts:
        with st.expander(account.name):
            svc_df = get_service_breakdown(account, start, end)
            st.plotly_chart(service_breakdown_chart(svc_df, account.name), key=f"monthly_svc_bar_{account.name}")

            if not svc_df.empty:
                selected_service = st.selectbox(
                    "Drill down into service",
                    options=svc_df["service"].tolist(),
                    key=f"monthly_svc_{account.name}",
                )
                if selected_service:
                    _render_drill_down(account, start, end, selected_service, key_prefix=f"monthly_{account.name}")


def _render_drill_down(account, start: str, end: str, service: str, key_prefix: str) -> None:
    """Render usage-type table and optional resource-level detail."""
    tab_usage, tab_resource = st.tabs(["By Usage Type", "By Resource"])

    with tab_usage:
        usage_df = get_usage_type_breakdown(account, start, end, service)
        if usage_df.empty:
            st.info("No usage-type data available.")
        else:
            st.dataframe(
                usage_df.style.format({"blended_cost": "${:,.4f}", "unblended_cost": "${:,.4f}"}),
                key=f"{key_prefix}_usage_table",
            )

    with tab_resource:
        res_df = get_resource_detail(account, start, end, service)
        if res_df.empty:
            st.info("No resource-level data available. Resource granularity may not be enabled for this account.")
        else:
            st.dataframe(
                res_df.style.format({"blended_cost": "${:,.4f}", "unblended_cost": "${:,.4f}"}),
                key=f"{key_prefix}_resource_table",
            )


def main() -> None:
    """Render the FinOps dashboard."""
    try:
        accounts = _load_accounts()
    except FileNotFoundError as exc:
        st.error(str(exc))
        st.stop()
    except ValueError as exc:
        st.error(f"Invalid accounts.yaml: {exc}")
        st.stop()

    selected_accounts, start_date, end_date = _sidebar(accounts)
    start = start_date.isoformat()
    end = end_date.isoformat()

    tab_last_week, tab_weekly, tab_monthly = st.tabs(["Last Week", "Weekly Overview", "Monthly (MTD)"])

    with tab_last_week:
        _last_week_tab(selected_accounts)

    with tab_weekly:
        if not selected_accounts:
            st.warning("Select at least one account in the sidebar.")
        else:
            _weekly_tab(selected_accounts, start, end)

    with tab_monthly:
        if not selected_accounts:
            st.warning("Select at least one account in the sidebar.")
        else:
            _monthly_tab(selected_accounts, start, end)


if __name__ == "__main__":
    main()
