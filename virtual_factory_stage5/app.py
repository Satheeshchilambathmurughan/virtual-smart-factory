"""Streamlit dashboard for the virtual multi-agent welding factory."""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from simulator import SCENARIOS, STRATEGIES, simulate

st.set_page_config(
    page_title="Virtual Smart Factory | Multi-Agent Scheduling",
    page_icon="🏭",
    layout="wide",
)

st.title("Virtual Smart Factory")
st.caption("Production scheduling and machine-breakdown recovery | Educational discrete-event simulation")

with st.sidebar:
    st.header("Factory controls")
    strategy = st.selectbox("Scheduling architecture", STRATEGIES, index=0)
    scenario = st.selectbox("Production scenario", SCENARIOS, index=2)
    repair_minutes = st.slider("W1 repair duration (minutes)", min_value=1, max_value=12, value=5,
                               disabled=scenario == "Normal production")
    st.divider()
    st.markdown("**Factory configuration**")
    st.write("Welding robots: W1 and W2")
    st.write("Inspection station: Q1")
    st.write("Orders: A, B and C (released at minute 0)")
    st.caption("W1 failure occurs at minute 6, just before Order C would start. Processing times are hypothetical.")

result = simulate(strategy, scenario, repair_minutes)

k1, k2, k3, k4 = st.columns(4)
k1.metric("Makespan", f"{result['makespan']} min")
k2.metric("Completed orders", f"{result['completed_orders']} / 3")
k3.metric("Mean flow time", f"{result['mean_flow_time']:.1f} min")
k4.metric("Reassignments", result["reassignments"])

st.subheader("Production Gantt chart")
colors = {"A": "#3779c8", "B": "#df8b38", "C": "#24977d"}
fig = go.Figure()

for name in ("A", "B", "C"):
    tasks = [t for t in result["schedule"] if t["order"] == name]
    for idx, task in enumerate(tasks):
        fig.add_trace(go.Bar(
            y=[task["machine"]],
            x=[task["end"] - task["start"]],
            base=[task["start"]],
            orientation="h",
            name=f"Order {name}",
            legendgroup=name,
            showlegend=idx == 0,
            marker_color=colors[name],
            text=[f"{name} | {task['operation'].title()}"],
            textposition="inside",
            hovertemplate=(
                f"Order {name} | {task['operation']}<br>"
                f"Machine: {task['machine']}<br>"
                f"Start: {task['start']} min<br>"
                f"Finish: {task['end']} min<extra></extra>"
            ),
        ))

for idx, outage in enumerate(result["repairs"]):
    fig.add_trace(go.Bar(
        y=[outage["machine"]],
        x=[outage["end"] - outage["start"]],
        base=[outage["start"]],
        orientation="h",
        name="Robot repair",
        showlegend=idx == 0,
        marker_color="rgba(180, 35, 40, 0.4)",
        marker_pattern_shape="/",
        hovertemplate=f"W1 down: {outage['start']}–{outage['end']} min<extra></extra>",
    ))

if result["repairs"]:
    fig.add_vline(x=6, line_color="#ad3030", line_dash="dash")

fig.update_layout(
    barmode="overlay",
    height=350,
    xaxis_title="Simulated time (minutes)",
    yaxis_title="Machine",
    yaxis=dict(categoryorder="array", categoryarray=["Q1", "W2", "W1"]),
    xaxis=dict(range=[0, result["makespan"] + 1], dtick=1),
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
    margin=dict(l=20, r=20, t=55, b=35),
)
st.plotly_chart(fig, width="stretch")

left, right = st.columns([1, 1])
with left:
    st.subheader("Machine utilization")
    utilization = pd.DataFrame([
        {"Machine": name, "Utilization (%)": round(result["utilization"][name], 1)}
        for name in ("W1", "W2", "Q1")
    ])
    st.bar_chart(utilization.set_index("Machine"), y="Utilization (%)")
    st.caption("Busy time divided by total makespan. Includes zero-productivity repair periods in the denominator.")
with right:
    st.subheader("Order completion times")
    finished = pd.DataFrame([
        {"Order": name, "Completed at (min)": result["completion_times"][name]}
        for name in ("A", "B", "C")
    ])
    st.dataframe(finished, hide_index=True, width="stretch")
    st.metric("Throughput", f"{result['throughput_per_hour']:.2f} orders/hour")

schedule_tab, agents_tab, events_tab, comparison_tab = st.tabs([
    "Scheduled operations", "Agent messages", "Event log", "Scenario comparison"
])

with schedule_tab:
    operations_df = pd.DataFrame(result["schedule"])[
        ["order", "machine", "operation", "start", "end"]
    ].rename(columns={"order": "Order", "machine": "Machine", "operation": "Operation",
                      "start": "Start (min)", "end": "Finish (min)"})
    st.dataframe(operations_df.sort_values(["Start (min)", "Machine"]), hide_index=True, width="stretch")
    st.download_button("Download operation schedule (CSV)", operations_df.to_csv(index=False).encode("utf-8"),
                       file_name="factory_schedule.csv", mime="text/csv")

with agents_tab:
    if result["messages"]:
        messages_df = pd.DataFrame(result["messages"])
        st.dataframe(messages_df, hide_index=True, width="stretch")
        st.download_button("Download agent messages (CSV)", messages_df.to_csv(index=False).encode("utf-8"),
                           file_name="agent_messages.csv", mime="text/csv")
    else:
        st.info("Centralized scheduling reads machine availability directly. Choose 'Multi-agent bidding' to view the CFP, PROPOSE, AWARD and CONFIRM messages.")

with events_tab:
    events_df = pd.DataFrame(result["events"])
    st.dataframe(events_df, hide_index=True, width="stretch")
    st.download_button("Download event log (CSV)", events_df.to_csv(index=False).encode("utf-8"),
                       file_name="factory_events.csv", mime="text/csv")

with comparison_tab:
    comparison = []
    for method in STRATEGIES:
        for case in SCENARIOS:
            trial = simulate(method, case, repair_minutes)
            comparison.append({
                "Architecture": method,
                "Scenario": case,
                "Makespan (min)": trial["makespan"],
                "Reassignments": trial["reassignments"],
            })
    comparison_df = pd.DataFrame(comparison)
    st.dataframe(comparison_df, hide_index=True, width="stretch")
    st.bar_chart(comparison_df.pivot(index="Scenario", columns="Architecture", values="Makespan (min)"))
    waiting = simulate(strategy, SCENARIOS[1], repair_minutes)
    adaptive = simulate(strategy, SCENARIOS[2], repair_minutes)
    improvement = 100 * (waiting["makespan"] - adaptive["makespan"]) / waiting["makespan"]
    st.write(f"For this repair duration, reassignment changes makespan from **{waiting['makespan']}** "
             f"to **{adaptive['makespan']} minutes** ({improvement:.1f}% reduction).")
    st.caption("Both architectures intentionally use the same earliest-completion rule. They can produce identical makespans; agent communication alone does not guarantee better performance.")

st.divider()
st.caption("Assumptions: deterministic processing times, one job per machine, no transport/setup times, "
           "no overlapping operations, instantaneous communication, and breakdown at a job boundary. "
           "This is a proof of concept rather than a validated factory digital twin.")
