# Virtual Smart Factory: Stage 5

A small reproducible welding-factory simulation with 2 robots, 1 inspection station and 3 orders. Compare a centralized earliest-completion heuristic with simulated multi-agent bidding, plus breakdown recovery at minute 6.

## Local run

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Streamlit Community Cloud

Upload `app.py`, `simulator.py` and `requirements.txt` to the root of a GitHub repository, then create an app at https://share.streamlit.io/ with `app.py` as the entry point.

## Expected default results

- Normal: 13 minutes
- W1 down at minute 6 for 5 minutes, wait for repairs: 18 minutes
- W1 down at minute 6 for 5 minutes, reassign Order C to W2: 14 minutes

Both architectures use the same earliest-completion rule. Differences are in the coordination and message logs, not expected makespan.

## Model limitations

This educational simulation does not support interrupted welding, mid-operation breakdowns, uncertain sensors, nonzero setup/transport times, or concurrent independent decision-making. All times are synthetic. Do not treat it as a production-ready digital twin.
