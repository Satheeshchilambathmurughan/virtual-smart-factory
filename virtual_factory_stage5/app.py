"""Virtual Smart Factory V2: 2D live simulation, order injection, sensor faults.

Run: streamlit run app.py
"""

import html
import time

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from simulator import SCENARIOS, STRATEGIES, VirtualFactory, run_complete

st.set_page_config(page_title="Virtual Smart Factory | Live Floor", page_icon="🏭", layout="wide")

PALETTE = ["#67a6ff", "#f6a858", "#39c9b0", "#c2a2ff", "#fd7d95", "#edce72", "#68d1f6"]


def order_color(name: str) -> str:
    index = (ord(name[0]) - ord("A")) if len(name) == 1 else 4
    return PALETTE[index % len(PALETTE)]


def html_text(x):
    return html.escape(str(x), quote=True)


def render_factory_svg(markup: str):
    """Render SVG inside an iframe: st.html sanitization can remove SVG elements."""
    if hasattr(st, "iframe"):
        # Streamlit 1.56+; automatically sizes the iframe to SVG content.
        st.iframe(markup, width="stretch", height="content", alt="Animated virtual factory floor")
    else:
        # Compatibility with Streamlit 1.49–1.55.
        import streamlit.components.v1 as components
        components.html(markup, height=630, scrolling=True)


def station_svg(x, y, w, h, machine, title, factory: VirtualFactory, now: float):
    if machine == "Q1":
        r = factory.inspector
    else:
        r = factory.robots[machine]
    failing = r.physically_down(factory.minute)
    warning = failing and r.reported_available
    working = r.current is not None
    if warning:
        status = "SENSOR CONFLICT"
        accent = "#fbbf24"
    elif failing:
        status = "DOWN / REPAIR"
        accent = "#fb7185"
    elif working:
        status = "INSPECTING" if machine == "Q1" else "WELDING"
        accent = "#48d5b5"
    else:
        status = "IDLE"
        accent = "#7b91b6"

    job = factory.orders.get(r.current) if working else None
    progress = max(0.0, min(1.0, (now - (job.inspection_start if machine == "Q1" else job.weld_start)) /
                            max(1, (r.busy_until - (job.inspection_start if machine == "Q1" else job.weld_start))))) if job else 0.0
    bar_x, bar_y, bar_w = x + 17, y + h - 17, w - 34
    body = f'''
    <rect x="{x}" y="{y}" width="{w}" height="{h}" rx="17" fill="#13243b" stroke="{accent}" stroke-width="2"/>
    <text x="{x+18}" y="{y+27}" class="station-title">{html_text(title)}</text>
    <text x="{x+w-15}" y="{y+27}" text-anchor="end" class="station-status" fill="{accent}">{status}</text>
    <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="7" rx="4" fill="#293b54"/>
    <rect x="{bar_x}" y="{bar_y}" width="{max(0,bar_w * progress):.1f}" height="7" rx="4" fill="{accent}"/>
    '''
    if machine == "Q1":
        body += f'''
        <rect x="{x+30}" y="{y+63}" width="83" height="50" rx="8" fill="#263a57" stroke="#718aaf"/>
        <rect x="{x+40}" y="{y+76}" width="62" height="20" rx="5" fill="#32536a"/>
        <g class="{'scanner' if working else ''}">
        <line x1="{x+46}" y1="{y+72}" x2="{x+46}" y2="{y+101}" stroke="#50ead4" stroke-width="4" stroke-linecap="round"/>
        </g>
        '''
    else:
        base_x, base_y = x + 62, y + 112
        body += f'''
        <g transform="translate({base_x} {base_y})">
            <rect x="-28" y="-5" width="56" height="13" rx="4" fill="#506c92"/>
            <circle cx="0" cy="-4" r="13" fill="#7a9ac5"/>
            <g class="{'welding-arm' if working else ''}">
                <line x1="0" y1="-4" x2="32" y2="-35" stroke="#9ac8fc" stroke-width="12" stroke-linecap="round"/>
                <circle cx="32" cy="-35" r="10" fill="#6c9bc8"/>
                <line x1="32" y1="-35" x2="58" y2="-17" stroke="#c6defc" stroke-width="9" stroke-linecap="round"/>
                <circle cx="58" cy="-17" r="7" fill="#e4f1ff"/>
                <circle cx="61" cy="-9" r="6" class="{'sparks' if working else 'hidden'}" fill="#ffd56e"/>
            </g>
        </g>
        '''
    if job:
        body += f'''
        <rect x="{x+125}" y="{y+66}" width="83" height="48" rx="9" fill="{order_color(job.name)}" fill-opacity="0.17" stroke="{order_color(job.name)}" stroke-width="2"/>
        <text x="{x+166}" y="{y+96}" class="part-text" text-anchor="middle">{html_text(job.name)}</text>
        <text x="{x+w-20}" y="{y+h-26}" class="small-text" text-anchor="end">{round(progress*100):d}%</text>
        '''
    else:
        extra = (f"Actual: DOWN / Sensor: AVAILABLE" if warning else
                 f"Back online at t={r.down_until}" if failing else "Ready for next order")
        body += f'<text x="{x+123}" y="{y+94}" class="small-text">{html_text(extra)}</text>'
    return body


def floor_svg(factory: VirtualFactory, now: float):
    waiting = [o.name for o in factory.orders.values() if o.status == "WAITING_WELD"]
    future = [o.name for o in factory.orders.values() if o.status == "PLANNED"]
    completed = [o.name for o in factory.orders.values() if o.status == "COMPLETED"]
    queue_lines = [" · ".join(waiting[i:i+4]) for i in range(0, min(len(waiting), 8), 4)] or ["(empty)"]
    done_lines = [" · ".join(completed[-8:][i:i+4]) for i in range(0, min(len(completed), 8), 4)] or ["(none yet)"]
    queue_svg = "".join(f'<text x="46" y="{250+i*21}" class="light-text">{html_text(line)}</text>' for i, line in enumerate(queue_lines))
    done_svg = "".join(f'<text x="996" y="{240+i*21}" class="light-text">{html_text(line)}</text>' for i, line in enumerate(done_lines))
    return f'''
    <div class="factory-wrapper">
    <style>
      .factory-wrapper {{ background:#0b172a;border-radius:18px;padding:8px;overflow:hidden; }}
      .factory-wrapper svg {{width:100%;height:auto;display:block;min-width:540px;}}
      .factory-wrapper .heading {{font:bold 20px system-ui;fill:#edf5ff}}
      .factory-wrapper .station-title {{font:bold 17px system-ui;fill:#f1f7ff}}
      .factory-wrapper .station-status {{font:bold 11px system-ui}}
      .factory-wrapper .small-text {{font:12px system-ui;fill:#adc3e3}}
      .factory-wrapper .part-text {{font:bold 27px system-ui;fill:#f1f7ff}}
      .factory-wrapper .light-text {{font:14px system-ui;fill:#d7e5fa}}
      .factory-wrapper .welding-arm {{ animation: arm-weld .62s ease-in-out infinite alternate;transform-origin:0px -4px;}}
      .factory-wrapper .sparks {{ animation: blink .4s ease-in-out infinite alternate; }}
      .factory-wrapper .scanner {{animation: scan 1s linear infinite alternate;}}
      .factory-wrapper .hidden {{display:none}}
      @keyframes arm-weld {{0% {{transform:rotate(-8deg)}} 100% {{transform:rotate(12deg)}}}}
      @keyframes blink {{from {{opacity:.15}} to {{opacity:1}}}}
      @keyframes scan {{from {{transform:translateX(0px)}} to {{transform:translateX(48px)}}}}
      @media (prefers-reduced-motion: reduce) {{.factory-wrapper .welding-arm,.factory-wrapper .sparks,.factory-wrapper .scanner {{animation:none;}}}}
    </style>
    <svg viewBox="0 0 1150 447" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Animated 2D robotic welding factory with queue, welding robots, inspection and finished products">
      <rect x="9" y="9" width="1132" height="429" rx="18" fill="#0c182b" stroke="#26354d" />
      <text x="34" y="39" class="heading">LIVE FACTORY FLOOR</text>
      <text x="1110" y="39" class="light-text" text-anchor="end">Simulated t = {now:.1f} min</text>
      <rect x="28" y="142" width="216" height="160" rx="17" fill="#13243b" stroke="#506c92" stroke-width="2"/>
      <text x="46" y="168" class="station-title">Order queue</text>
      <text x="46" y="195" class="light-text">Waiting: {len(waiting)}</text>
      <text x="46" y="215" class="small-text">Planned arrivals: {len(future)}</text>
      {queue_svg}
      <path d="M245 222 H280 V119 H302" stroke="#6b8eb7" stroke-width="7" fill="none" stroke-linecap="round"/>
      <path d="M280 222 V328 H302" stroke="#6b8eb7" stroke-width="7" fill="none" stroke-linecap="round"/>
      <polygon points="305,119 293,111 293,127" fill="#a3bedf"/>
      <polygon points="305,328 293,320 293,336" fill="#a3bedf"/>
      {station_svg(310, 54, 280, 150, 'W1', 'W1 · Welding robot', factory, now)}
      {station_svg(310, 250, 280, 150, 'W2', 'W2 · Welding robot', factory, now)}
      <path d="M593 130 H631 V225 H653" stroke="#6b8eb7" stroke-width="7" fill="none" stroke-linecap="round"/>
      <path d="M593 325 H631 V225" stroke="#6b8eb7" stroke-width="7" fill="none" stroke-linecap="round"/>
      <polygon points="656,225 644,217 644,233" fill="#a3bedf"/>
      {station_svg(665, 153, 270, 150, 'Q1', 'Q1 · Inspection', factory, now)}
      <path d="M940 225 H967" stroke="#6b8eb7" stroke-width="7" fill="none" stroke-linecap="round"/>
      <polygon points="970,225 958,217 958,233" fill="#a3bedf"/>
      <rect x="978" y="142" width="148" height="160" rx="17" fill="#132c34" stroke="#48d5b5" stroke-width="2"/>
      <text x="997" y="170" class="station-title">Finished</text>
      <text x="997" y="201" class="light-text">{len(completed)} / {len(factory.orders)} orders</text>
      {done_svg}
      <text x="38" y="418" class="small-text">Animated robot arms and scanner are simulated; no physical machines are connected.</text>
    </svg>
    </div>
    '''




def top_view_svg(factory: VirtualFactory, now: float):
    def machine_state(machine: str):
        if machine == "Q1":
            r = factory.inspector
        else:
            r = factory.robots[machine]
        failing = r.physically_down(factory.minute)
        warning = failing and r.reported_available
        working = r.current is not None
        if warning:
            status = "SENSOR FAULT"
            accent = "#fbbf24"
        elif failing:
            status = "DOWN"
            accent = "#fb7185"
        elif working:
            status = "BUSY"
            accent = "#48d5b5"
        else:
            status = "AVAILABLE"
            accent = "#7b91b6"
        job = factory.orders.get(r.current) if working else None
        return r, status, accent, job, working

    def robot_cell(x, y, machine: str, title: str):
        r, status, accent, job, working = machine_state(machine)
        order_name = job.name if job else "–"
        part_fill = order_color(order_name) if job else "#23334d"
        pulse_class = "robot-spin" if working else ""
        spark_class = "arc-pulse" if working else "hidden"
        sensor_note = "Telemetry says AVAILABLE" if status == "SENSOR FAULT" else (
            f"Recovery at t={r.down_until}" if status == "DOWN" else "Ready"
        )
        return f"""
        <g>
          <rect x="{x}" y="{y}" width="260" height="165" rx="18" fill="#13243b" stroke="{accent}" stroke-width="2"/>
          <text x="{x+18}" y="{y+28}" class="station-title">{html_text(title)}</text>
          <text x="{x+242}" y="{y+28}" text-anchor="end" class="station-status" fill="{accent}">{status}</text>
          <rect x="{x+20}" y="{y+46}" width="220" height="96" rx="12" fill="#0f1a2b" stroke="#4b648a" stroke-dasharray="7 6"/>
          <rect x="{x+92}" y="{y+73}" width="76" height="42" rx="10" fill="{part_fill}" fill-opacity="0.18" stroke="{part_fill}" stroke-width="2"/>
          <text x="{x+130}" y="{y+100}" text-anchor="middle" class="part-text-small">{html_text(order_name)}</text>
          <circle cx="{x+57}" cy="{y+92}" r="17" fill="#58769d"/>
          <g transform="translate({x+57} {y+92})">
            <g class="{pulse_class}">
            <line x1="0" y1="0" x2="32" y2="-18" stroke="#9ac8fc" stroke-width="11" stroke-linecap="round"/>
            <circle cx="32" cy="-18" r="8" fill="#6c9bc8"/>
            <line x1="32" y1="-18" x2="58" y2="-4" stroke="#d8ebff" stroke-width="8" stroke-linecap="round"/>
            <circle cx="58" cy="-4" r="6" fill="#eef7ff"/>
            <circle cx="66" cy="-4" r="6" class="{spark_class}" fill="#ffd56e"/>
            </g>
          </g>
          <text x="{x+20}" y="{y+156}" class="small-text">{html_text(sensor_note)}</text>
        </g>
        """

    def inspection_cell(x, y):
        r, status, accent, job, working = machine_state("Q1")
        order_name = job.name if job else "–"
        part_fill = order_color(order_name) if job else "#23334d"
        scanner_class = "scanner" if working else ""
        return f"""
        <g>
          <rect x="{x}" y="{y}" width="240" height="165" rx="18" fill="#13243b" stroke="{accent}" stroke-width="2"/>
          <text x="{x+18}" y="{y+28}" class="station-title">Q1 · Inspection station</text>
          <text x="{x+220}" y="{y+28}" text-anchor="end" class="station-status" fill="{accent}">{status}</text>
          <rect x="{x+25}" y="{y+55}" width="190" height="78" rx="12" fill="#23354f" stroke="#718aaf"/>
          <rect x="{x+82}" y="{y+78}" width="76" height="34" rx="8" fill="{part_fill}" fill-opacity="0.18" stroke="{part_fill}" stroke-width="2"/>
          <text x="{x+120}" y="{y+100}" text-anchor="middle" class="part-text-small">{html_text(order_name)}</text>
          <g class="{scanner_class}">
             <line x1="{x+50}" y1="{y+65}" x2="{x+50}" y2="{y+125}" stroke="#50ead4" stroke-width="5" stroke-linecap="round"/>
          </g>
          <text x="{x+20}" y="{y+156}" class="small-text">Optical quality inspection and release</text>
        </g>
        """

    waiting = [o.name for o in factory.orders.values() if o.status == "WAITING_WELD"]
    completed = [o.name for o in factory.orders.values() if o.status == "COMPLETED"]
    w1_block = robot_cell(190, 66, "W1", "W1 · 6-axis welding robot")
    w2_block = robot_cell(190, 265, "W2", "W2 · 6-axis welding robot")
    q1_block = inspection_cell(560, 164)
    waiting_preview = " · ".join(waiting[:6]) if waiting else "(empty)"
    completed_preview = " · ".join(completed[-6:]) if completed else "(none yet)"
    return f"""
    <div class="factory-wrapper">
    <style>
      .factory-wrapper {{ background:#0b172a;border-radius:18px;padding:8px;overflow:hidden; }}
      .factory-wrapper svg {{width:100%;height:auto;display:block;min-width:540px;}}
      .factory-wrapper .heading {{font:bold 20px system-ui;fill:#edf5ff}}
      .factory-wrapper .station-title {{font:bold 17px system-ui;fill:#f1f7ff}}
      .factory-wrapper .station-status {{font:bold 11px system-ui}}
      .factory-wrapper .small-text {{font:12px system-ui;fill:#adc3e3}}
      .factory-wrapper .light-text {{font:14px system-ui;fill:#d7e5fa}}
      .factory-wrapper .part-text-small {{font:bold 17px system-ui;fill:#f1f7ff}}
      .factory-wrapper .robot-spin {{ animation: top-robot .9s ease-in-out infinite alternate; transform-box:fill-box; transform-origin:10% 50%; }}
      .factory-wrapper .arc-pulse {{ animation: blink .35s ease-in-out infinite alternate; }}
      .factory-wrapper .scanner {{ animation: scan 1.0s linear infinite alternate; }}
      .factory-wrapper .hidden {{display:none}}
      @keyframes top-robot {{0% {{transform:rotate(-9deg)}} 100% {{transform:rotate(12deg)}}}}
      @keyframes blink {{from {{opacity:.18}} to {{opacity:1}}}}
      @keyframes scan {{from {{transform:translateX(0px)}} to {{transform:translateX(106px)}}}}
      @media (prefers-reduced-motion: reduce) {{.factory-wrapper .robot-spin,.factory-wrapper .arc-pulse,.factory-wrapper .scanner {{animation:none;}}}}
    </style>
    <svg viewBox="0 0 1050 500" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Top view of a production line with two 6-axis welding robots and one inspection station">
      <rect x="10" y="10" width="1030" height="480" rx="18" fill="#0c182b" stroke="#26354d" />
      <text x="34" y="40" class="heading">FACTORY TOP VIEW · PRODUCTION LINE</text>
      <text x="1010" y="40" text-anchor="end" class="light-text">Simulated t = {now:.1f} min</text>

      <rect x="28" y="171" width="118" height="112" rx="15" fill="#13243b" stroke="#506c92" stroke-width="2"/>
      <text x="46" y="196" class="station-title">Infeed</text>
      <text x="46" y="221" class="small-text">Waiting: {len(waiting)}</text>
      <text x="46" y="244" class="small-text">{html_text(waiting_preview)}</text>

      <path d="M146 227 H175 V148 H186" stroke="#6b8eb7" stroke-width="8" fill="none" stroke-linecap="round"/>
      <path d="M146 227 H175 V347 H186" stroke="#6b8eb7" stroke-width="8" fill="none" stroke-linecap="round"/>
      <polygon points="189,148 176,140 176,156" fill="#a3bedf"/>
      <polygon points="189,347 176,339 176,355" fill="#a3bedf"/>

      {w1_block}
      {w2_block}

      <path d="M450 148 H515 V227 H553" stroke="#6b8eb7" stroke-width="8" fill="none" stroke-linecap="round"/>
      <path d="M450 347 H515 V227" stroke="#6b8eb7" stroke-width="8" fill="none" stroke-linecap="round"/>
      <polygon points="556,227 543,219 543,235" fill="#a3bedf"/>

      {q1_block}

      <path d="M800 246 H850" stroke="#6b8eb7" stroke-width="8" fill="none" stroke-linecap="round"/>
      <polygon points="853,246 840,238 840,254" fill="#a3bedf"/>
      <rect x="860" y="190" width="158" height="112" rx="15" fill="#132c34" stroke="#48d5b5" stroke-width="2"/>
      <text x="880" y="214" class="station-title">Outfeed</text>
      <text x="880" y="239" class="small-text">Completed: {len(completed)} / {len(factory.orders)}</text>
      <text x="880" y="262" class="small-text">{html_text(completed_preview)}</text>

      <text x="34" y="470" class="small-text">Top view only: synthetic factory layout with two robotic welding cells feeding a single inspection station.</text>
    </svg>
    </div>
    """

def gantt_chart(factory: VirtualFactory, now: float):
    fig = go.Figure()
    shown = set()
    for op in factory.operations:
        name = op["order"]
        fig.add_trace(go.Bar(
            y=[op["machine"]], x=[op["end"] - op["start"]], base=[op["start"]],
            orientation="h", name=f"Order {name}", legendgroup=name,
            showlegend=(name not in shown and len(shown) < 9),
            marker_color=order_color(name),
            hovertemplate=(f"Order {name}: {op['operation']}<br>"
                           f"{op['machine']} · {op['start']}–{op['end']} min<extra></extra>"),
        ))
        shown.add(name)
    for idx, outage in enumerate(factory.repairs):
        fig.add_trace(go.Bar(
            y=[outage["machine"]], x=[outage["end"]-outage["start"]],
            base=[outage["start"]], orientation="h",
            marker_color="rgba(237,85,110,.37)", marker_pattern_shape="/",
            name="Actual downtime", showlegend=(idx==0),
        ))
    fig.add_vline(x=now, line_color="#d54c55", line_dash="dash",
                  annotation_text=f"Now {now:.1f}", annotation_position="top")
    fig.update_layout(
        barmode="overlay", height=330, xaxis_title="Simulated minutes",
        yaxis=dict(categoryorder="array", categoryarray=["Q1", "W2", "W1"]),
        xaxis=dict(range=[0, max(17, now + 5, max((t['end'] for t in factory.operations), default=0)+1)]),
        legend=dict(orientation="h", yanchor="bottom", y=1.08, x=0),
        margin=dict(l=12, r=12, t=55, b=35),
    )
    return fig


st.title("Virtual Smart Factory · Live 2D")
st.caption("Multi-agent production control · Synthetic orders · Faulty sensor detection · Simulated factory-floor animation")

with st.sidebar:
    st.header("Factory settings")
    chosen_strategy = st.selectbox("Architecture", STRATEGIES)
    chosen_scenario = st.selectbox("Scenario", SCENARIOS)
    chosen_orders = st.slider("Initial orders", 3, 20, 10)
    speed = st.slider("Seconds per simulated minute", 0.4, 2.0, 0.8, 0.2)
    st.caption("Lower = faster. Each machine processes one order at a time.")
    st.divider()
    st.write("**Stations:** W1, W2 welding; Q1 inspection")
    st.write("**Scenario:** At minute 6, W1 may fail for five minutes. In the faulty-sensor case, its telemetry falsely continues to report AVAILABLE.")
    st.caption("First orders arrive at t=0 (A, B), t=6 (C). Later orders enter every two minutes. These arrivals are identical across scenarios.")

config_key = (chosen_orders, chosen_strategy, chosen_scenario)
if st.session_state.get("factory_config_key") != config_key:
    st.session_state.factory_config_key = config_key
    st.session_state.factory_sim = VirtualFactory(chosen_orders, chosen_strategy, chosen_scenario)
    st.session_state.factory_clock = 0.0
    st.session_state.factory_running = False
    st.session_state.factory_last_wall = time.monotonic()


@st.fragment(run_every="0.5s")
def live_view():
    factory: VirtualFactory = st.session_state.factory_sim
    wall = time.monotonic()
    if st.session_state.factory_running:
        delta = max(0.0, min(wall - st.session_state.factory_last_wall, 3.0))
        st.session_state.factory_clock += delta / speed
        factory.advance_to(st.session_state.factory_clock)
        if factory.done:
            st.session_state.factory_running = False
            st.session_state.factory_clock = float(factory.makespan)
    st.session_state.factory_last_wall = wall

    action1, action2, action3, action4 = st.columns([1.2, 1, 1.6, 2])
    with action1:
        if st.button("Pause" if st.session_state.factory_running else "Start / Resume", use_container_width=True):
            st.session_state.factory_running = not st.session_state.factory_running
            st.session_state.factory_last_wall = time.monotonic()
    with action2:
        if st.button("Step +1 min", use_container_width=True):
            st.session_state.factory_running = False
            st.session_state.factory_clock = float(factory.minute + 1)
            factory.advance_to(st.session_state.factory_clock)
    with action3:
        if st.button("+ Inject urgent order", use_container_width=True):
            factory.inject_urgent_order()
    with action4:
        if st.button("Reset simulation", use_container_width=True):
            st.session_state.factory_sim = VirtualFactory(*config_key)
            st.session_state.factory_clock = 0.0
            st.session_state.factory_running = False
            st.session_state.factory_last_wall = time.monotonic()
            st.rerun(scope="fragment")

    clock = st.session_state.factory_clock
    render_factory_svg(floor_svg(factory, clock))

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Simulated time", f"{clock:.1f} min")
    k2.metric("Completed", f"{factory.completed_count} / {len(factory.orders)}")
    k3.metric("Sensor mismatches", factory.sensor_conflicts)
    k4.metric("Makespan", f"{factory.makespan} min" if factory.done else "In progress")

    if factory.done:
        st.success(f"All {len(factory.orders)} orders completed. Makespan: {factory.makespan} simulated minutes.")
    elif not st.session_state.factory_running:
        st.caption("Simulation paused. Select Start / Resume, Step +1 min, or inject an urgent order.")

    topview_tab, gantt_tab, orders_tab, logs_tab, comparison_tab = st.tabs([
        "Factory top view", "Production Gantt", "Orders & machine KPIs", "Agent messages & faults", "Scenario comparison"
    ])
    with topview_tab:
        render_factory_svg(top_view_svg(factory, clock))
        st.caption("Top-down schematic of the line: two 6-axis welding robot cells feeding one inspection station. Colors reflect live machine state.")
    with gantt_tab:
        st.plotly_chart(gantt_chart(factory, clock), width="stretch")
        st.caption("Bars show operations that have started; the dashed line is the current simulation time. Hatched bars mark actual downtime.")
    with orders_tab:
        df_orders = pd.DataFrame([{
            "Order": o.name, "Priority": "URGENT" if o.priority else "Normal",
            "Released at": o.release_at, "Due": o.due_at,
            "Status": o.status.replace("_", " "), "Robot": o.assigned_robot or "–",
            "Weld done": o.weld_end, "Inspection done": o.inspection_end,
        } for o in factory.orders.values()])
        st.dataframe(df_orders, hide_index=True, width="stretch", height=280)
        util = factory.utilization(clock)
        st.write("**Utilization of elapsed simulated time**")
        st.dataframe(pd.DataFrame([{"Machine": m, "Utilization (%)": round(v,1)} for m,v in util.items()]),
                     hide_index=True, width="stretch")
        st.download_button("Download order report", df_orders.to_csv(index=False).encode(),
                           file_name="factory_orders_v2.csv", mime="text/csv", key="dl_orders")
    with logs_tab:
        a, b = st.columns(2)
        with a:
            st.write("**Event log**")
            st.dataframe(pd.DataFrame(factory.events), hide_index=True, width="stretch", height=280)
        with b:
            st.write("**Agent communication**")
            if factory.messages:
                st.dataframe(pd.DataFrame(factory.messages), hide_index=True, width="stretch", height=280)
            else:
                st.info("Select Multi-agent bidding to see CFP, PROPOSE, AWARD, CONFIRM and REJECT.")
        if factory.sensor_conflicts:
            st.warning("A false availability report was detected. The physical machine interlock rejected the start and the robot was quarantined until recovery.")
        event_df = pd.DataFrame(factory.events)
        st.download_button("Download event log", event_df.to_csv(index=False).encode(),
                           file_name="factory_events_v2.csv", mime="text/csv", key="dl_events")
    with comparison_tab:
        trials = []
        for architecture in STRATEGIES:
            for scen in SCENARIOS:
                result = run_complete(chosen_orders, architecture, scen)
                trials.append({
                    "Architecture": architecture, "Scenario": scen,
                    "Makespan (min)": result.makespan,
                    "Sensor mismatches": result.sensor_conflicts,
                    "Orders": chosen_orders,
                })
        st.dataframe(pd.DataFrame(trials), hide_index=True, width="stretch")
        st.caption("Offline comparisons use identical initial orders and release times, with the same earliest-finish heuristic. The table excludes live urgent orders. Fault handling is simplified and no physical PLC is connected.")


live_view()
st.caption("Research prototype, not a PLC, ROS controller or safety-certified digital twin. Physical availability is checked independently of simulated sensor telemetry before welding starts.")
