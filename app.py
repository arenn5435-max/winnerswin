"""
Polymarket whale flow -- Streamlit app.

Run:  streamlit run app.py
Needs: whale_flow.py and whale_data.py in the same folder.

Tab 1  Analyze a game : type a team / matchup (or paste a polymarket.com link)
Tab 2  Scan leagues   : pick sports/leagues, rank every live / soon-starting game
"""

import datetime as dt

import pandas as pd
import streamlit as st

import whale_data as wd

st.set_page_config(page_title="Polymarket Whale Flow", page_icon="🐋", layout="wide")

if getattr(wd, "DATA_VERSION", 0) < 13:
    st.error("whale_data.py in this app is an old version. Replace it with the latest whale_data.py "
             "(it should contain the line DATA_VERSION = 13), commit it, then reboot the app from 'Manage app'.")
    st.code(f"The app is loading: {getattr(wd, '__file__', '?')}\nIts DATA_VERSION: {getattr(wd, 'DATA_VERSION', 'missing')}")
    st.stop()

# ---------- shared formatting ----------
MONEY = st.column_config.NumberColumn(format="$%,.0f")
PCT = st.column_config.NumberColumn(format="%.0f%%")
PTS = st.column_config.NumberColumn(format="%+.0f")
CENTS = st.column_config.NumberColumn(format="%.0f¢")
INT = st.column_config.NumberColumn(format="%d")

SIDE_CONFIG = {
    "Line %": PCT, "Wallets": INT, "Wallets %": PCT, "Cash in $": MONEY, "Cash %": PCT,
    "Cash − Line (pts)": PTS, "Value now $": MONEY, "Avg entry ¢": CENTS,
    "Holders' P&L $": st.column_config.NumberColumn(format="$%,.0f"),
    "Median $/wallet": MONEY, "Top-10 share %": PCT,
}


def gap_color(v):
    if pd.isna(v) or abs(v) < 3:
        return ""
    return "color: #1a9850" if v > 0 else "color: #d73027"


def is_play(wallets_pct, cash_pct, cash_usd, wmin, wmax, cmax, min_cash):
    """
    A side is a play when ALL of these hold:
      1) its share of wallets is between wmin and wmax (default 25-49%)
      2) its share of cash is higher than its share of wallets
      3) its share of cash is no more than cmax (default 51%)
      4) the cash on that side is at least min_cash (default $500)
    """
    if wallets_pct is None or cash_pct is None or pd.isna(wallets_pct) or pd.isna(cash_pct):
        return False
    if cash_usd is None or pd.isna(cash_usd):
        return False
    return bool(wmin <= wallets_pct < wmax + 1 and cash_pct > wallets_pct
                and cash_pct < cmax + 1 and cash_usd >= min_cash)


def play_misses(wallets_pct, cash_pct, cash_usd, wmin, wmax, cmax, min_cash):
    """List the play rules a side fails (empty list = it is a play)."""
    miss = []
    if not (wmin <= wallets_pct < wmax + 1):
        miss.append(f"wallets {wallets_pct:.0f}% is outside {wmin}-{wmax}%")
    if not (cash_pct > wallets_pct):
        miss.append(f"cash {cash_pct:.0f}% is not higher than wallets {wallets_pct:.0f}%")
    if not (cash_pct < cmax + 1):
        miss.append(f"cash {cash_pct:.0f}% is above the {cmax}% max")
    if not (cash_usd >= min_cash):
        miss.append(f"cash ${cash_usd:,.0f} is under ${min_cash:,.0f}")
    return miss


def show_pick(sides):
    """Pick a side the same way the scan does: a side that passes every play rule."""
    plays, notes = [], []
    for sd in sides:
        miss = play_misses(sd["wallet_pct"], sd["cash_pct"], sd["cash"], P_WMIN, P_WMAX, P_CMAX, P_MINCASH)
        if not miss:
            plays.append(sd)
        else:
            notes.append(f"**{sd['Side']}**: " + "; ".join(miss))
    if plays:
        for sd in plays:
            st.success(f"✅ PLAY: **{sd['Side']}** · {sd['wallet_pct']:.0f}% of wallets, {sd['cash_pct']:.0f}% of cash "
                       f"(${sd['cash']:,.0f}), line {wd.line_text(sd['price'])}")
    else:
        st.warning("No play on this market. " + "  \n".join(notes))


def live_row(row):
    """Light gray wash across the whole row for live games (works in light and dark themes)."""
    if row.get("Play"):
        return ["background-color: rgba(255,215,0,0.45)"] * len(row)
    return ["background-color: rgba(128,128,128,0.25)" if row["Status"] == "LIVE" else ""] * len(row)


def top_scroll_table(df: pd.DataFrame):
    """Static HTML table whose horizontal scrollbar sits ABOVE the table (flip the box, flip the content back)."""
    fmt = {"Line %": "{:.0f}%", "Wallets %": "{:.0f}%", "Cash %": "{:.0f}%", "Cash − Line (pts)": "{:+.0f}",
           "Total cash $": "${:,.0f}", "Value now $": "${:,.0f}", "Wallets": "{:,.0f}", "Cash $": "${:,.0f}"}
    sty = (df.style.apply(live_row, axis=1).map(gap_color, subset=["Cash − Line (pts)"])
           .format({k: v for k, v in fmt.items() if k in df.columns}, na_rep="—").hide(axis="index"))
    st.markdown(
        """<style>
        .tscroll{overflow-x:auto;transform:rotateX(180deg);padding:2px 0}
        .tscroll .inner{transform:rotateX(180deg);display:inline-block;min-width:100%}
        .tscroll table{border-collapse:collapse;font-size:13px;white-space:nowrap;width:100%}
        .tscroll th{text-align:left;padding:6px 10px;border-bottom:2px solid rgba(128,128,128,.5)}
        .tscroll td{padding:5px 10px;border-bottom:1px solid rgba(128,128,128,.2)}
        </style><div class="tscroll"><div class="inner">""" + sty.to_html() + "</div></div>",
        unsafe_allow_html=True)


def show_sides(df: pd.DataFrame):
    """The small headline table (line, wallets %, cash %, cash in, value now) + a detail expander."""
    df = df.copy()
    df["Play"] = ["✓" if is_play(r["Wallets %"], r["Cash %"], r["Cash in $"], P_WMIN, P_WMAX, P_CMAX, P_MINCASH) else ""
                  for _, r in df.iterrows()]
    small = ["Side", "Play", "Line", "Wallets", "Wallets %", "Cash in $", "Cash %", "Value now $", "Cash − Line (pts)"]

    def play_row(row):
        return ["background-color: rgba(255,215,0,0.45)" if (P_HIGHLIGHT and row["Play"]) else ""] * len(row)

    st.dataframe(df[small].style.apply(play_row, axis=1).map(gap_color, subset=["Cash − Line (pts)"]),
                 hide_index=True, use_container_width=True, column_config=SIDE_CONFIG)
    with st.expander("More columns (line normalised, avg entry, holders' P&L, concentration)"):
        st.dataframe(df, hide_index=True, use_container_width=True, column_config=SIDE_CONFIG)


def render_scan_results(df, items, key, goto_msg):
    """The scan results table + filters + 'open full analysis'. Used by BOTH tabs so results are identical."""
    if df.empty:
        st.warning("No games with holder data found.")
        return
    df = df.copy()
    df["Play"] = ["✓" if (P_HIGHLIGHT and is_play(r["Wallets %"], r["Cash %"], r["Cash $"],
                                                  P_WMIN, P_WMAX, P_CMAX, P_MINCASH)) else ""
                  for _, r in df.iterrows()]
    f1, f2, f3 = st.columns(3)
    only_div = f1.checkbox("Only crowd ≠ money", key=f"{key}_div")
    only_plays = f1.checkbox("Only plays (yellow)", key=f"{key}_plays")
    min_cash = f2.number_input("Min total cash $", 0, 10_000_000, 1000, 1000, key=f"{key}_mincash")
    sort_by = f3.selectbox("Sort by", ["Live first, then cash", "Biggest |cash − line|", "Most cash",
                                       "Cash %", "Wallets %"], key=f"{key}_sort")
    v = df.copy()
    v["_i"] = range(len(v))
    if only_plays:
        v = v[v["Play"] != ""]
    if only_div:
        v = v[v["Crowd ≠ money"]]
    v = v[v["Total cash $"] >= min_cash]
    n_all, n_shown = len(df), len(v)
    if v.empty:
        reasons = []
        if only_div:
            reasons.append("crowd and money are on the same side in every market")
        if only_plays:
            reasons.append("no side passes the play rules")
        if min_cash:
            reasons.append(f"total cash is under ${min_cash:,.0f}")
        st.warning("Nothing left after your filters (" + "; ".join(reasons or ["no rows"]) + "). "
                   "Untick a filter to see all %d rows." % n_all)
        return
    st.caption(f"Showing {n_shown} of {n_all} rows after filters.")
    if sort_by == "Biggest |cash − line|":
        v = v.reindex(v["Cash − Line (pts)"].abs().sort_values(ascending=False).index)
    elif sort_by == "Most cash":
        v = v.sort_values("Total cash $", ascending=False)
    elif sort_by == "Cash %":
        v = v.sort_values("Cash %", ascending=False)
    elif sort_by == "Wallets %":
        v = v.sort_values("Wallets %", ascending=False)

    cols = ["Status", "Sport", "League", "Game", "Market", "Starts", "Side", "Play", "Line %", "Wallets %",
            "Cash %", "Cash − Line (pts)", "Cash $", "Value now $", "Wallets", "Total cash $",
            "Crowd side", "Crowd ≠ money", "Partial count"]
    view = st.radio("Table view", ["Interactive (sortable)", "Scrollbar on top"],
                    horizontal=True, label_visibility="collapsed", key=f"{key}_view")
    if view.startswith("Scrollbar"):
        top_scroll_table(v[cols])
    else:
        st.dataframe(v[cols].style.apply(live_row, axis=1).map(gap_color, subset=["Cash − Line (pts)"]),
                     hide_index=True, use_container_width=True, height=min(80 + 36 * len(v), 700),
                     column_config={"Line %": PCT, "Wallets %": PCT, "Cash %": PCT, "Cash − Line (pts)": PTS,
                                    "Cash $": MONEY, "Total cash $": MONEY, "Value now $": MONEY, "Wallets": INT})
    st.caption("Yellow rows are plays, gray rows are live. Each game has one row per side. Cash − Line = its share of cash minus the line's "
               "implied probability (positive: more money than the price implies). "
               "“Partial count” = holder depth cut off, so wallet counts are lower bounds.")
    st.download_button("Download results (CSV)", v[cols].to_csv(index=False), f"{key}.csv", "text/csv", key=f"{key}_dl")
    if not v.empty:
        pick = st.selectbox("Open a game in the analyzer", v["_i"], key=f"{key}_pick",
                            format_func=lambda i: f"{df.loc[i, 'Game']} · {df.loc[i, 'Side']} ({df.loc[i, 'Market']})")
        if st.button("Open full analysis", key=f"{key}_open"):
            st.session_state["from_scan"] = items[pick]["market"]
            if goto_msg:
                st.success(goto_msg)


# ---------- cached data calls ----------
@st.cache_data(ttl=120, show_spinner=False)
def c_search(query, only_live, hide_decided):
    return wd.search_games(query, only_live=only_live, hide_decided=hide_decided)


@st.cache_data(ttl=20, show_spinner=False)
def c_analyze(market, min_shares, pages, flow, sharp, top_n, tz):
    return wd.analyze_market(market, min_shares=min_shares, max_pages=pages, include_flow=flow,
                             sharp=sharp, top_holders=top_n, tz=tz)


@st.cache_data(ttl=3600, show_spinner=False)
def c_leagues():
    return wd.list_leagues()


# ---------- sidebar ----------
with st.sidebar:
    st.header("Settings")
    tz = st.text_input("Time zone", wd.DEFAULT_TZ)
    min_shares = st.number_input("Ignore holders under (shares)", 0.0, 1000.0, 1.0, 1.0)
    st.caption("Holder depth = pages of 100 holders per side. More pages = fuller wallet counts, slower.")
    pages = st.slider("Holder depth (analyzer)", 1, 100, 30)
    top_n = st.slider("Top holders shown per side", 3, 25, 10)
    hide_decided = st.checkbox("Hide decided games (a side at 99¢ or more)", True,
                               help="Removes markets priced 99¢/1¢ or beyond, which are effectively settled.")
    st.divider()
    st.subheader("Play rules (yellow)")
    P_HIGHLIGHT = st.checkbox("Highlight plays in yellow", True)
    P_WMIN = st.number_input("Wallets % from", 0, 100, 25)
    P_WMAX = st.number_input("Wallets % to", 0, 100, 49)
    P_CMAX = st.number_input("Cash % max", 0, 100, 51)
    P_MINCASH = st.number_input("Min cash on that side $", 0, 10_000_000, 500, 100)
    st.caption("A side is a play when its wallets % is in the range, its cash % is higher than its wallets % "
               "(up to the max), and the cash on that side is at least the minimum. "
               "These rules apply to both tabs.")
    st.divider()
    if st.button("Refresh prices now"):
        st.cache_data.clear()
        st.rerun()
    st.divider()
    st.caption("Data: Polymarket Gamma + Data API v2 (public, no key). "
               "Cash in = what current holders paid for their open shares. "
               "Value now = those shares at the current price.")

st.title("🐋 Polymarket whale flow")
tab_game, tab_scan = st.tabs(["Analyze a game", "Scan leagues"])


# =====================================================================
# TAB 1 -- analyze one game
# =====================================================================
def render_analysis(res: dict):
    m = res["market"]
    st.subheader(m.get("_event_title") or m.get("question") or "Market")
    meta = []
    if m.get("_event_live"):
        meta.append("🔴 LIVE")
    if m.get("sportsMarketType"):
        meta.append(m["sportsMarketType"])
    if m.get("line") is not None:
        meta.append(f"line {m['line']}")
    start = wd._parse_dt(m.get("_start_iso"))
    if start:
        meta.append(f"starts {wd.fmt_local(start, tz)}")
    meta.append(f"prices: {'live order book' if all(s['live_price'] for s in res['sides']) else 'cached (may lag)'}")
    meta.append(f"updated {wd.fmt_local(res['updated'], tz)}")
    st.caption(" · ".join(meta))

    for w in res["warnings"]:
        st.warning(w)

    sides = res["sides"]
    if sides:
        cols = st.columns(len(sides))
        for c, s in zip(cols, sides):
            c.metric(s["Side"], wd.line_text(s["price"]),
                     f"${s['cash']:,.0f} cash · {s['wallets']:,} wallets", delta_color="off")
    if sides:
        show_pick(sides)
    if res["verdict"]:
        st.info(res["verdict"])

    show_sides(res["sides_df"])
    st.download_button("Download table (CSV)", res["sides_df"].to_csv(index=False),
                       "sides.csv", "text/csv")

    t1, t2, t3, t4 = st.tabs(["Top holders", "Taker vs maker flow", "Maker whales", "Sharp check"])
    with t1:
        st.dataframe(res["top_holders_df"], hide_index=True, use_container_width=True, column_config={
            "Shares": st.column_config.NumberColumn(format="%,.0f"), "Cash in $": MONEY,
            "Value now $": MONEY, "Avg entry ¢": CENTS, "P&L this market $": MONEY})
        st.caption("Recent form: D/W/M # = rank on Polymarket's sports leaderboard (day / week / month).")
    with t2:
        if res["flow_df"] is None:
            st.caption("Flow was switched off for this run.")
        else:
            st.caption("Taker = paid up to trade now (aggressor). Maker = resting order that got filled.")
            st.dataframe(res["flow_df"], hide_index=True, use_container_width=True, column_config={
                "Taker buys $": MONEY, "Taker sells $": MONEY, "Net aggressor $": MONEY,
                "Maker $": MONEY, "Taker %": PCT})
            st.markdown("**Biggest aggressive fills**")
            st.dataframe(res["big_trades_df"], hide_index=True, use_container_width=True,
                         column_config={"Price ¢": CENTS, "Size $": MONEY})
    with t3:
        if res["whales_df"] is None or res["whales_df"].empty:
            st.caption("No maker whales found (or flow was off).")
        else:
            st.dataframe(res["whales_df"], hide_index=True, use_container_width=True, column_config={
                "Resting $ absorbed": MONEY, "Share of resting volume %": PCT, "% on that side": PCT,
                "Recent realized PnL $": MONEY})
    with t4:
        if res["sharp_df"] is None:
            st.caption("Tick “Sharp check” in the form above and run again. It looks up each top holder's recent "
                       "realized P&L (about 1 request per wallet, so it's slower).")
        else:
            st.dataframe(res["sharp_summary_df"], hide_index=True, use_container_width=True,
                         column_config={"% of checked cash from profitable wallets": PCT})
            st.dataframe(res["sharp_df"], hide_index=True, use_container_width=True,
                         column_config={"Cash in $": MONEY, "Recent realized PnL $": MONEY})


with tab_game:
    with st.form("game_form"):
        query = st.text_input("Game", placeholder="e.g. Cavaliers Pelicans  ·  or paste a polymarket.com/event/... link")
        g_type_labels = st.multiselect("Bet types", ["Moneyline", "Spread", "Over/Under"],
                                       default=["Moneyline", "Spread", "Over/Under"],
                                       help="Spread and Over/Under use each game's main (busiest) line.")
        g_status_label = st.radio("Games to include", ["All games", "Live only", "Exclude live (not started yet)"],
                                  horizontal=True)
        g1, g2 = st.columns(2)
        g_depth = g1.slider("Holder depth (pages of 100/side)", 1, 10, 1)
        g_deepen = g2.checkbox("Take a closer look at the biggest games", True,
                               help="After the quick read, re-reads the markets with the most money on them at a much deeper holder depth.")
        g_sharp = st.checkbox("Sharp check when opening full analysis (slower)", False)
        go = st.form_submit_button("Find game", type="primary")

    if go and query.strip():
        g_types = tuple({"Moneyline": "moneyline", "Spread": "spread", "Over/Under": "total"}[t]
                        for t in g_type_labels) or ("moneyline", "spread", "total")
        g_status = {"All games": "all", "Live only": "live"}.get(g_status_label, "upcoming")
        gbar = st.progress(0.0, text="Searching Polymarket…")

        def gprog(done, total, text):
            gbar.progress(min(done / max(total, 1), 1.0), text=f"{text}: {done}/{total}")

        try:
            gdf, gitems, greport = wd.scan_search(query, status=g_status, depth_pages=g_depth, min_shares=min_shares,
                                                  max_games=100, tz=tz, progress=gprog,
                                                  deepen_top=15 if g_deepen else 0, market_types=g_types,
                                                  hide_decided=hide_decided)
            st.session_state["game_scan"] = (gdf, gitems, greport, dt.datetime.now(dt.timezone.utc))
            st.session_state["game_sharp"] = g_sharp
            st.session_state.pop("from_scan", None)
        except Exception as e:
            st.error(f"Search failed: {e}")
        gbar.empty()

    gscan = st.session_state.get("game_scan")
    if gscan:
        gdf, gitems, greport, gwhen = gscan
        st.caption(f"{greport['events']} games found · {greport['analyzed']} markets analysed "
                   f"(of {greport['markets']}) · {wd.fmt_local(gwhen, tz)}")
        if gdf.empty:
            st.warning("No open markets with holder data matched. Try just a team name, or paste the event link.")
        else:
            render_scan_results(gdf, gitems, "game", None)
        if greport["errors"]:
            with st.expander(f"Diagnostics ({len(greport['errors'])} errors)"):
                for e in greport["errors"][:50]:
                    st.text(e)

    # full analysis of a game opened from either tab
    if st.session_state.get("from_scan"):
        st.divider()
        st.caption("Full analysis")
        try:
            with st.spinner("Loading…"):
                render_analysis(c_analyze(st.session_state["from_scan"], min_shares, pages, True,
                                          bool(st.session_state.get("game_sharp")), top_n, tz))
        except Exception as e:
            st.error(f"Analysis failed: {e}")


# =====================================================================
# TAB 2 -- scan leagues
# =====================================================================
with tab_scan:
    try:
        leagues = c_leagues()
    except Exception as e:
        leagues = []
        st.error(f"Couldn't load the league list: {e}")

    if leagues:
        sports = sorted({l["sport"] for l in leagues})
        with st.form("scan_form"):
            s1, s2 = st.columns(2)
            pick_sports = s1.multiselect("Sports", sports, default=[x for x in sports if x in ("Basketball", "Football", "Tennis")] or sports[:1])
            league_opts = [l for l in leagues if l["sport"] in pick_sports] if pick_sports else leagues
            pick_leagues = s2.multiselect("Leagues (blank = all in the chosen sports)",
                                          [f"{l['sport']} · {l['league']}" for l in league_opts])
            st.caption("Leagues are split out under each sport (e.g. Basketball · NBA, NCAAM, WNBA; Tennis · ATP, WTA).")
            a1, a2, a3, a4 = st.columns(4)
            ahead = a1.slider("Show games starting in the next (hours)", 1, 72, 24)
            back = a2.slider("Also show games that started up to (hours ago)", 0, 12, 6)
            depth = a3.slider("Holder depth (pages of 100/side)", 1, 10, 1)
            max_games = a4.slider("Max games", 5, 100, 100)
            type_labels = st.multiselect("Bet types", ["Moneyline", "Spread", "Over/Under"], default=["Moneyline", "Spread", "Over/Under"],
                                         help="Spread and Over/Under use each game's main (busiest) line.")
            market_types = tuple({"Moneyline": "moneyline", "Spread": "spread", "Over/Under": "total"}[t]
                                 for t in type_labels) or ("moneyline",)
            status_label = st.radio("Games to include", ["All games", "Live only", "Exclude live (not started yet)"],
                                    horizontal=True)
            status = {"All games": "all", "Live only": "live"}.get(status_label, "upcoming")
            d1, d2 = st.columns(2)
            deepen = d1.checkbox("Take a closer look at the biggest games", True,
                                 help="After the quick scan, re-reads the games with the most money on them, "
                                      "counting far more holders so their wallet counts and cash totals are fuller.")
            deepen_n = d2.slider("How many of the biggest games", 1, 50, 15)
            run = st.form_submit_button("Scan", type="primary")

        if run:
            chosen = [l for l in league_opts if not pick_leagues or f"{l['sport']} · {l['league']}" in pick_leagues]
            if not chosen:
                st.warning("Pick at least one sport.")
            else:
                bar = st.progress(0.0, text="Starting…")

                def prog(done, total, text):
                    bar.progress(min(done / max(total, 1), 1.0), text=f"{text}: {done}/{total}")

                try:
                    df, items, report = wd.scan_games(chosen, hours_ahead=ahead, hours_back=back, depth_pages=depth,
                                                      min_shares=min_shares, max_games=max_games, tz=tz, progress=prog,
                                                      deepen_top=deepen_n if deepen else 0, status=status, hide_decided=hide_decided,
                                                      market_types=market_types)
                    st.session_state["scan"] = (df, items, report, dt.datetime.now(dt.timezone.utc))
                except Exception as e:
                    st.error(f"Scan failed: {e}")
                bar.empty()

        scan = st.session_state.get("scan")
        if scan:
            df, items, report, when = scan
            st.caption(f"Scanned {report['leagues']} leagues · {report['events']} games found · "
                       f"{report['analyzed']} analysed (of {report['markets']} markets) · {wd.fmt_local(when, tz)}")
            if report["markets"] > report["analyzed"] + len(report["errors"]) and report["markets"] > 0:
                st.caption("Raise “Max games” to cover the rest; games with no holders yet are skipped.")
            render_scan_results(df, items, "scan", "Loaded. Switch to the “Analyze a game” tab.")
            if report.get("debug"):
                with st.expander("Why each game was counted as live or upcoming (send me this if a game is wrong)"):
                    st.dataframe(pd.DataFrame(report["debug"]), hide_index=True, use_container_width=True)
            if report["errors"]:
                with st.expander(f"Diagnostics ({len(report['errors'])} errors)"):
                    for e in report["errors"][:50]:
                        st.text(e)
