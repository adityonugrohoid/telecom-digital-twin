"""User session-based event generation (handover failures and complaints)."""

from __future__ import annotations

import numpy as np
import pandas as pd


def generate_handover_fail_events(
    sessions_kpis: pd.DataFrame,
    seed: int = 42,
    target_rate: float = 0.005,  # 0.5% of sessions
    latency_thresh_ms: float = 600.0,
    loss_thresh_pct: float = 1.0,
) -> pd.DataFrame:
    """Generate handover failure events based on session KPI thresholds.
    
    Session-local rare event based on KPI thresholds.
    Uses deterministic ranking to cap at target_rate.
    
    Args:
        sessions_kpis: Session KPI DataFrame.
        seed: Random seed for reproducibility.
        target_rate: Target rate of sessions with handover failures.
        latency_thresh_ms: Latency threshold in ms for candidate selection.
        loss_thresh_pct: Packet loss threshold in % for candidate selection.
        
    Returns:
        DataFrame with handover failure event records.
    """
    required = {"session_id", "user_id", "timestamp_start", "latency_ms", "packet_loss_pct", "qoe_score"}
    missing = required - set(sessions_kpis.columns)
    if missing:
        raise ValueError(f"sessions_kpis missing required columns: {missing}")

    df = sessions_kpis[list(required)].copy()

    # Candidate filter
    cand = df[(df["latency_ms"] >= latency_thresh_ms) & (df["packet_loss_pct"] >= loss_thresh_pct)].copy()
    if cand.empty:
        return pd.DataFrame(columns=["event_id", "user_id", "session_id", "event_type", "severity", "timestamp"])

    # Deterministic score: higher means more likely
    score = 0.6 * (cand["latency_ms"] / 1000.0) + 0.4 * (cand["packet_loss_pct"] / 5.0)
    cand["handover_fail_score"] = score

    # Cap to target rate
    n_target = max(1, int(round(target_rate * len(df))))
    cand = cand.sort_values(["handover_fail_score", "timestamp_start"], ascending=[False, True]).head(n_target)

    # Severity based on qoe_score bands
    def sev(q: float) -> int:
        if q < 1.5:
            return 3
        if q < 2.0:
            return 2
        if q < 2.5:
            return 1
        return 1

    out = pd.DataFrame(
        {
            "user_id": cand["user_id"].values,
            "session_id": cand["session_id"].values,
            "event_type": "handover_fail",
            "severity": [sev(float(q)) for q in cand["qoe_score"].values],
            "timestamp": pd.to_datetime(cand["timestamp_start"]),
        }
    )

    out.insert(0, "event_id", [f"EHF{idx:010d}" for idx in range(1, len(out) + 1)])
    return out


def generate_complaint_events(
    sessions_kpis: pd.DataFrame,
    bad_qoe_threshold: float = 2.5,
    window_days: int = 7,
    min_bad_sessions: int = 3,
    min_distinct_bad_days: int = 2,
    cooldown_days: int = 7,
) -> pd.DataFrame:
    """Generate complaint events from rolling-window QoE analysis.
    
    Triggers complaint when:
    - In last 7 days: bad sessions >= 3 AND span >= 2 distinct days
    - Cooldown: 7 days after complaint
    - Timestamp/session_id: most recent triggering session
    - Severity based on avg QoE in last 7 days
    
    Args:
        sessions_kpis: Session KPI DataFrame.
        bad_qoe_threshold: QoE threshold below which session is "bad".
        window_days: Rolling window size in days.
        min_bad_sessions: Minimum bad sessions to trigger complaint.
        min_distinct_bad_days: Minimum distinct days with bad sessions.
        cooldown_days: Cooldown period after a complaint.
        
    Returns:
        DataFrame with complaint event records.
    """
    required = {"session_id", "user_id", "timestamp_start", "qoe_score"}
    missing = required - set(sessions_kpis.columns)
    if missing:
        raise ValueError(f"sessions_kpis missing required columns: {missing}")

    df = sessions_kpis[["session_id", "user_id", "timestamp_start", "qoe_score"]].copy()
    df["timestamp_start"] = pd.to_datetime(df["timestamp_start"])
    df = df.sort_values(["user_id", "timestamp_start"]).reset_index(drop=True)

    # Precompute day bucket for distinct-day logic
    df["day"] = df["timestamp_start"].dt.date
    df["is_bad"] = df["qoe_score"] < bad_qoe_threshold

    events = []
    eid = 1

    # Process per user
    for user_id, g in df.groupby("user_id", sort=False):
        g = g.reset_index(drop=True)

        last_complaint_ts = None

        # Use two pointers for rolling 7-day window
        left = 0
        for right in range(len(g)):
            ts_r = g.loc[right, "timestamp_start"]
            window_start = ts_r - pd.Timedelta(days=window_days)

            # Move left pointer to maintain window
            while left < right and g.loc[left, "timestamp_start"] < window_start:
                left += 1

            # Cooldown check
            if last_complaint_ts is not None and ts_r < (last_complaint_ts + pd.Timedelta(days=cooldown_days)):
                continue

            window = g.loc[left:right].copy()

            bad = window[window["is_bad"]]
            if len(bad) < min_bad_sessions:
                continue

            if bad["day"].nunique() < min_distinct_bad_days:
                continue

            # Severity based on avg QoE in window
            avg_q = float(window["qoe_score"].mean())
            if avg_q < 1.5:
                sev = 3
            elif avg_q < 2.0:
                sev = 2
            else:
                sev = 1

            # Create complaint on the triggering session (right)
            events.append(
                {
                    "event_id": f"ECP{eid:010d}",
                    "user_id": user_id,
                    "session_id": g.loc[right, "session_id"],
                    "event_type": "complaint",
                    "severity": int(sev),
                    "timestamp": ts_r,
                }
            )
            eid += 1
            last_complaint_ts = ts_r

    return pd.DataFrame(events)
