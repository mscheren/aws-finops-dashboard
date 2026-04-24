"""Plotly figure builders for the FinOps dashboard."""

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go


def last_week_pie_chart(df: pd.DataFrame, account_name: str) -> go.Figure:
    """Pie chart showing last week's cost split by service for one account.

    Args:
        df: DataFrame with columns: service, blended_cost.
        account_name: Display name for the chart title.

    Returns:
        Plotly Figure.
    """
    if df.empty:
        return _empty_figure(f"No data available for {account_name}.")
    fig = px.pie(
        df,
        names="service",
        values="blended_cost",
        title=f"{account_name}",
    )
    fig.update_traces(textposition="inside", textinfo="percent+label")
    fig.update_layout(showlegend=True)
    return fig


def weekly_overview_chart(df: pd.DataFrame) -> go.Figure:
    """Grouped bar chart showing weekly blended cost per account.

    Args:
        df: DataFrame with columns: account, week_start, blended_cost.

    Returns:
        Plotly Figure.
    """
    if df.empty:
        return _empty_figure("No data available for the selected period.")
    fig = px.bar(
        df,
        x="week_start",
        y="blended_cost",
        color="account",
        barmode="group",
        labels={"week_start": "Week Starting", "blended_cost": "Cost (USD)", "account": "Account"},
        title="Weekly Cost by Account",
    )
    fig.update_layout(xaxis_tickangle=-30, legend_title_text="Account")
    return fig


def monthly_overview_chart(df: pd.DataFrame) -> go.Figure:
    """Grouped bar chart showing monthly blended cost per account.

    Args:
        df: DataFrame with columns: account, month, blended_cost.

    Returns:
        Plotly Figure.
    """
    if df.empty:
        return _empty_figure("No data available for the selected period.")
    fig = px.bar(
        df,
        x="month",
        y="blended_cost",
        color="account",
        barmode="group",
        labels={"month": "Month", "blended_cost": "Cost (USD)", "account": "Account"},
        title="Monthly Cost by Account (MTD for current month)",
    )
    fig.update_layout(xaxis_tickangle=-30, legend_title_text="Account")
    return fig


def service_breakdown_chart(df: pd.DataFrame, account_name: str, key_suffix: str = "") -> go.Figure:
    """Horizontal bar chart showing cost breakdown by service for one account.

    Args:
        df: DataFrame with columns: service, blended_cost.
        account_name: Display name for the chart title.
        key_suffix: Unused, kept for call-site compatibility.

    Returns:
        Plotly Figure.
    """
    if df.empty:
        return _empty_figure(f"No service data available for {account_name}.")
    fig = px.bar(
        df.head(20),
        x="blended_cost",
        y="service",
        orientation="h",
        labels={"blended_cost": "Cost (USD)", "service": "Service"},
        title=f"Service Breakdown — {account_name}",
    )
    fig.update_layout(yaxis={"categoryorder": "total ascending"})
    return fig


def _empty_figure(message: str) -> go.Figure:
    """Return a blank figure with a centered annotation."""
    fig = go.Figure()
    fig.add_annotation(
        text=message,
        xref="paper",
        yref="paper",
        x=0.5,
        y=0.5,
        showarrow=False,
        font={"size": 14},
    )
    fig.update_layout(xaxis_visible=False, yaxis_visible=False)
    return fig
