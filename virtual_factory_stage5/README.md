# Virtual Smart Factory V2

A live-steppable **simulated** robotic welding plant in Streamlit: two welding robots (W1/W2), one inspection station (Q1), 3–20 automatically released synthetic orders, manual urgent-order injection, an animated 2D shop floor, and deliberately false sensor telemetry.

## Run locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Update the existing Streamlit app

The GitHub repository currently contains these files in `virtual_factory_stage5/`. In GitHub, open **that existing folder**, then use **Add file → Upload files** and select these V2 files. Commit the changes. Keep your existing Streamlit entry point as `virtual_factory_stage5/app.py`.

**Do not create a second nested folder.** The updated app can be published at the same Streamlit URL after the GitHub commit triggers redeployment.

If you instead create a brand-new repository, upload these files at the root and set the Streamlit main file path to `app.py`.

## What the simulation models

- A/B are released at simulated minute 0. C is released at minute 6. D onward arrive at minutes 8, 10, 12, etc. The same initial orders and release times are used in each test scenario.
- At minute 6, W1 can fail for 5 minutes. With correct sensor telemetry, order C uses W2 directly.
- With a **false AVAILABLE** W1 reading, W1 incorrectly submits a bid for Order C. An independent simulated machine start acknowledgement rejects the unsafe start, and W1 is quarantined until recovery; C is reassigned to W2.
- User-triggered urgent orders X1, X2 ... are injected at the current simulated minute and placed ahead of normal waiting orders.
- The user can Start/Pause, advance one simulated minute, reset, change playback speed, and inspect Gantt, KPIs, event logs and agent messages.
- Robots have a simple CSS arm animation when welding, inspection has a moving scanner and workstation labels show actual state.
- Two coordination choices are included: multi-agent bidding messages or a centralized earliest-finish heuristic. The dispatch logic is deliberately shared so differences isolate coordination, not optimization superiority.

## Expected three-order outputs

| Scenario | Makespan | Sensor mismatches |
|---|---:|---:|
| Normal production | 13 min | 0 |
| W1 breakdown, correct DOWN report | 14 min | 0 |
| W1 down, false AVAILABLE report | 14 min | 1 |

## Automated tests

```bash
python -m unittest -v test_simulator.py
```

The tests cover all scheduling modes with 3, 5, 10 and 20 orders, sensor conflicts, and injecting new orders while running or after completion.

## Modeling limitations

This is a deterministic discrete-minute educational simulation, not physical robot control. Communication and confirmation take zero simulated time. Robot motion is illustrative 2D animation (not a kinematic model), no actual sensor or PLC is connected, and faults occur at a convenient job boundary. Future work: realistic transport, setup and energy use; mid-operation interruptions; communication delays; heartbeat expiry; rescheduling benchmarks and stochastic experiment repeats.
