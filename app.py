from datetime import datetime, timezone

import pandas as pd
import plotly.express as px
from dash import Dash, Input, Output, dash_table, dcc, html

from src.data import (
    calculate_kpis,
    fetch_earthquakes,
    filter_earthquakes,
    hourly_activity,
    magnitude_distribution,
)

DARK = "#111827"
PANEL = "#1F2937"
TEXT = "#F9FAFB"

app = Dash(__name__, title="Seismic Watch")

app.layout = html.Div(
    style={
        "backgroundColor": DARK,
        "color": TEXT,
        "minHeight": "100vh",
        "padding": "25px",
        "fontFamily": "Arial, sans-serif",
    },
    children=[
        html.H1("Seismic Watch", style={"textAlign": "center"}),
        html.P(
            "Live Earthquake Intelligence Dashboard",
            style={"textAlign": "center", "color": "#9CA3AF"},
        ),
        html.Hr(style={"borderColor": "#374151"}),
        html.Div(
            style={
                "display": "flex",
                "gap": "30px",
                "alignItems": "center",
                "flexWrap": "wrap",
                "marginBottom": "25px",
            },
            children=[
                html.Div([
                    html.Label("Select Time Window"),
                    dcc.Dropdown(
                        id="time-window",
                        options=[
                            {"label": "Past Hour", "value": "past_hour"},
                            {"label": "Past Day", "value": "past_day"},
                            {"label": "Past Week", "value": "past_week"},
                            {"label": "Past Month", "value": "past_month"},
                        ],
                        value="past_day",
                        clearable=False,
                        style={"color": "#111827", "width": "220px"},
                    ),
                ]),
                html.Div(
                    [
                        html.Label("Minimum Magnitude"),
                        dcc.Slider(
                            id="magnitude-filter",
                            min=0,
                            max=8,
                            step=0.5,
                            value=0,
                            marks={i: str(i) for i in range(9)},
                            tooltip={"placement": "bottom", "always_visible": True},
                            included=False,
                        ),
                    ],
                    style={"width": "300px"},
                ),
            ],
        ),
        html.Div(
            id="kpi-container",
            style={
                "display": "grid",
                "gridTemplateColumns": "repeat(4, minmax(150px, 1fr))",
                "gap": "15px",
                "marginBottom": "25px",
            },
            children=[
                html.Div(
                    [html.H4("Events"), html.H2(id="event-count", children="N/A")],
                    style={"backgroundColor": PANEL, "padding": "15px", "borderRadius": "8px"},
                ),
                html.Div(
                    [
                        html.H4("Largest Magnitude"),
                        html.H2(id="max-magnitude", children="N/A"),
                        html.P(id="max-location"),
                    ],
                    style={"backgroundColor": PANEL, "padding": "15px", "borderRadius": "8px"},
                ),
                html.Div(
                    [html.H4("Mean Depth"), html.H2(id="mean-depth", children="N/A")],
                    style={"backgroundColor": PANEL, "padding": "15px", "borderRadius": "8px"},
                ),
                html.Div(
                    [html.H4("Tsunami Flags"), html.H2(id="tsunami-count", children="N/A")],
                    style={"backgroundColor": PANEL, "padding": "15px", "borderRadius": "8px"},
                ),
            ],
        ),
        dcc.Graph(id="earthquake-map"),
        html.Div(
            style={
                "display": "grid",
                "gridTemplateColumns": "repeat(2, minmax(0, 1fr))",
                "gap": "20px",
            },
            children=[
                dcc.Graph(id="hourly-chart"),
                dcc.Graph(id="magnitude-chart"),
            ],
        ),
        html.H3("Recent Earthquake Events", style={"marginTop": "30px"}),
        dash_table.DataTable(
            id="earthquake-table",
            columns=[
                {"name": "Time (UTC)", "id": "time"},
                {"name": "Location", "id": "place"},
                {"name": "Magnitude", "id": "mag", "type": "numeric"},
                {"name": "Depth (km)", "id": "depth_km", "type": "numeric"},
                {"name": "Latitude", "id": "lat", "type": "numeric"},
                {"name": "Longitude", "id": "lon", "type": "numeric"},
                {"name": "Tsunami", "id": "tsunami"},
                {"name": "USGS Details", "id": "url", "presentation": "markdown"},
            ],
            data=[],
            page_size=10,
            sort_action="native",
            filter_action="native",
            style_table={"overflowX": "auto"},
            style_header={
                "backgroundColor": PANEL,
                "color": "white",
                "fontWeight": "bold",
                "border": "1px solid #374151",
            },
            style_cell={
                "backgroundColor": PANEL,
                "color": TEXT,
                "padding": "10px",
                "textAlign": "left",
                "minWidth": "90px",
                "maxWidth": "250px",
                "whiteSpace": "normal",
            },
            style_data_conditional=[
                {"if": {"row_index": "odd"}, "backgroundColor": "#263449"}
            ],
        ),
        dcc.Interval(id="refresh-interval", interval=60 * 1000, n_intervals=0),
        html.Div(
            id="last-updated",
            style={
                "textAlign": "center",
                "marginTop": "30px",
                "color": "#9CA3AF",
                "fontSize": "13px",
            },
        ),
    ],
)


@app.callback(
    [
        Output("event-count", "children"),
        Output("max-magnitude", "children"),
        Output("max-location", "children"),
        Output("mean-depth", "children"),
        Output("tsunami-count", "children"),
        Output("earthquake-map", "figure"),
        Output("hourly-chart", "figure"),
        Output("magnitude-chart", "figure"),
        Output("earthquake-table", "data"),
        Output("last-updated", "children"),
    ],
    [
        Input("refresh-interval", "n_intervals"),
        Input("time-window", "value"),
        Input("magnitude-filter", "value"),
    ],
)
def refresh_dashboard(n_intervals, window, min_mag):
    df = fetch_earthquakes(window=window)
    filtered_df = filter_earthquakes(df, min_magnitude=min_mag or 0)
    kpis = calculate_kpis(filtered_df)

    max_magnitude = (
        f"M{kpis['max_mag']:.1f}" if kpis["max_mag"] is not None else "N/A"
    )
    mean_depth = (
        f"{kpis['mean_depth']:.1f} km"
        if kpis["mean_depth"] is not None
        else "N/A"
    )

    if filtered_df.empty:
        world_fig = px.scatter_geo(title="Where is the earth moving?")
    else:
        world_fig = px.scatter_geo(
            filtered_df,
            lat="lat",
            lon="lon",
            size="mag",
            color="depth_km",
            hover_name="place",
            hover_data={"mag": ":.2f", "depth_km": ":.2f", "time": True},
            projection="natural earth",
            color_continuous_scale="Turbo",
            size_max=25,
            title="Where is the earth moving?",
        )

    world_fig.update_layout(
        paper_bgcolor=DARK,
        plot_bgcolor=DARK,
        font_color=TEXT,
        geo={
            "bgcolor": DARK,
            "showland": True,
            "landcolor": "#263449",
            "showocean": True,
            "oceancolor": "#172033",
            "showcountries": True,
            "countrycolor": "#4B5563",
        },
        margin={"l": 10, "r": 10, "t": 50, "b": 10},
    )

    hourly_df = hourly_activity(filtered_df)
    hourly_fig = px.bar(
        hourly_df,
        x="hour",
        y="count",
        title="Earthquakes per Hour",
        labels={"hour": "Hour (UTC)", "count": "Number of Events"},
        color_discrete_sequence=["#38BDF8"],
    )
    hourly_fig.update_layout(
        paper_bgcolor=DARK,
        plot_bgcolor=PANEL,
        font_color=TEXT,
        xaxis_title="Hour (UTC)",
        yaxis_title="Earthquake Count",
    )

    magnitudes = magnitude_distribution(filtered_df)
    histogram_fig = px.histogram(
        x=magnitudes,
        nbins=20,
        title="Magnitude Distribution",
        labels={"x": "Magnitude", "y": "Number of Events"},
        color_discrete_sequence=["#F97316"],
    )
    histogram_fig.update_layout(
        paper_bgcolor=DARK,
        plot_bgcolor=PANEL,
        font_color=TEXT,
        xaxis_title="Magnitude",
        yaxis_title="Number of Events",
    )

    table_df = filtered_df.head(50).copy()
    if not table_df.empty:
        table_df["time"] = table_df["time"].dt.strftime("%Y-%m-%d %H:%M:%S")
        table_df["tsunami"] = table_df["tsunami"].map({0: "No", 1: "Yes"})
        table_df["url"] = table_df["url"].apply(
            lambda url: f"[View USGS Event]({url})" if pd.notna(url) and url else "N/A"
        )

    updated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    footer = (
        "Data Source: USGS Earthquake Hazards Program | "
        f"Refresh Interval: 60 seconds | Last Checked: {updated} | "
        "All timestamps in UTC"
    )

    return (
        str(kpis["event_count"]),
        max_magnitude,
        kpis["max_place"],
        mean_depth,
        str(kpis["tsunami_count"]),
        world_fig,
        hourly_fig,
        histogram_fig,
        table_df.to_dict("records"),
        footer,
    )


server = app.server

if __name__ == "__main__":
    app.run(debug=False, host="127.0.0.1", port=8050)
