"""
OS Concepts Dashboard  -  Process States | CPU Scheduling | Memory | Disk Scheduling
OS PBL project  |  Python + psutil + Tkinter + Matplotlib
Run:  pip install psutil matplotlib   then   python osdash.py
"""
import csv
import math
import os
import platform
import random
import subprocess
import sys
import time
import tkinter as tk
from collections import deque
from datetime import datetime
from tkinter import filedialog, messagebox, ttk

import psutil
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

HISTORY, REFRESH_MS = 60, 1000
NCPU = psutil.cpu_count() or 1
GREEN, ORANGE, RED, BLUE, PURPLE = "#2e9e5b", "#e08a1e", "#d64545", "#2f6fd6", "#8a5cd6"
COLORS = ["#4e79a7", "#f28e2b", "#59a14f", "#e15759", "#76b7b2", "#edc948", "#b07aa1", "#ff9da7", "#9c755f", "#bab0ac"]


def level_color(p):
    return GREEN if p < 60 else ORANGE if p < 85 else RED


def fmt_bytes(n):
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or u == "TB":
            return f"{int(n)} B" if u == "B" else f"{n:.1f} {u}"
        n /= 1024


def fmt_uptime(s):
    d, r = divmod(int(s), 86400)
    h, r = divmod(r, 3600)
    m, s = divmod(r, 60)
    return (f"{d}d " if d else "") + f"{h:02d}:{m:02d}:{s:02d}"


# =====================================================================
#  PURE OS ALGORITHMS (CPU scheduling, page replacement, disk scheduling)
# =====================================================================
ALGOS = ["FCFS", "SJF (non-preemptive)", "SRTF (preemptive)", "Priority (non-preemptive)",
         "Priority (preemptive)", "Round Robin"]
SHORT = {"FCFS": "FCFS", "SJF (non-preemptive)": "SJF", "SRTF (preemptive)": "SRTF",
         "Priority (non-preemptive)": "Prio-NP", "Priority (preemptive)": "Prio-P", "Round Robin": "RR"}


def simulate(procs, algo, quantum=2):
    """procs: list of dict(at, bt, pr). Returns (gantt[(idx,start,end)], completion_times)."""
    n = len(procs)
    rem = [p["bt"] for p in procs]
    ct, gantt = [0] * n, []

    def add(i, s, e):
        if gantt and gantt[-1][0] == i and gantt[-1][2] == s:
            gantt[-1] = (i, gantt[-1][1], e)
        else:
            gantt.append((i, s, e))

    done, t = 0, 0
    if algo == "Round Robin":
        order = sorted(range(n), key=lambda i: (procs[i]["at"], i))
        rq, nxt = deque(), 0
        while done < n:
            while nxt < n and procs[order[nxt]]["at"] <= t:
                rq.append(order[nxt]); nxt += 1
            if not rq:
                t = procs[order[nxt]]["at"]; continue
            i = rq.popleft()
            run = min(quantum, rem[i])
            add(i, t, t + run); t += run; rem[i] -= run
            while nxt < n and procs[order[nxt]]["at"] <= t:
                rq.append(order[nxt]); nxt += 1
            if rem[i] > 0:
                rq.append(i)
            else:
                ct[i] = t; done += 1
    else:
        keys = {"FCFS": lambda i: (procs[i]["at"], i),
                "SJF (non-preemptive)": lambda i: (procs[i]["bt"], procs[i]["at"], i),
                "SRTF (preemptive)": lambda i: (rem[i], procs[i]["at"], i),
                "Priority (non-preemptive)": lambda i: (procs[i]["pr"], procs[i]["at"], i),
                "Priority (preemptive)": lambda i: (procs[i]["pr"], procs[i]["at"], i)}
        key = keys[algo]
        preemptive = algo in ("SRTF (preemptive)", "Priority (preemptive)")
        while done < n:
            ready = [i for i in range(n) if procs[i]["at"] <= t and rem[i] > 0]
            if not ready:
                t = min(procs[i]["at"] for i in range(n) if rem[i] > 0); continue
            i = min(ready, key=key)
            run = 1 if preemptive else rem[i]
            add(i, t, t + run); t += run; rem[i] -= run
            if rem[i] == 0:
                ct[i] = t; done += 1
    return gantt, ct


def metrics(procs, ct, gantt):
    rows = []
    for p, c in zip(procs, ct):
        tat = c - p["at"]
        rows.append((c, tat, tat - p["bt"]))
    n = len(procs)
    return rows, sum(r[2] for r in rows) / n, sum(r[1] for r in rows) / n, max(len(gantt) - 1, 0)


def priority_of(nice):
    """Map the OS priority/nice value of a live process to 1 (highest) .. 5 (lowest)."""
    if nice is None:
        return 3
    if os.name == "nt":
        table = {getattr(psutil, "REALTIME_PRIORITY_CLASS", -1): 1, getattr(psutil, "HIGH_PRIORITY_CLASS", -1): 1,
                 getattr(psutil, "ABOVE_NORMAL_PRIORITY_CLASS", -1): 2, getattr(psutil, "NORMAL_PRIORITY_CLASS", -1): 3,
                 getattr(psutil, "BELOW_NORMAL_PRIORITY_CLASS", -1): 4, getattr(psutil, "IDLE_PRIORITY_CLASS", -1): 5}
        return table.get(nice, 3)
    return 1 + round(4 * (max(-20, min(19, nice)) + 20) / 39)


def live_workload(n=6):
    """Build a scheduling workload from REAL processes: burst = CPU time used, arrival = start time, priority = nice."""
    rows = []
    for p in psutil.process_iter(["pid", "name", "create_time", "cpu_times", "nice"]):
        try:
            i = p.info
            if not i["cpu_times"] or not i["name"]:
                continue
            cpu = i["cpu_times"].user + i["cpu_times"].system
            if cpu > 0:
                rows.append((i["name"].replace(" ", "_"), i["pid"], i["create_time"] or 0, cpu, i["nice"]))
        except Exception:
            continue
    rows.sort(key=lambda r: -r[3])
    top = rows[:30]
    rows = random.sample(top, min(n, len(top)))
    if not rows:
        return []
    mx = max(r[3] for r in rows)
    t0, t1 = min(r[2] for r in rows), max(r[2] for r in rows)
    out = []
    for name, pid, created, cpu, nice in rows:
        at = round(8 * (created - t0) / (t1 - t0)) if t1 > t0 else 0
        bt = 1 + round(11 * math.sqrt(cpu / mx))
        out.append((f"{name}[{pid}]", at, bt, priority_of(nice)))
    return out


def page_replace(refs, nframes, algo):
    frames, faults, ptr, last, cols = [None] * nframes, 0, 0, {}, []
    for t, pg in enumerate(refs):
        fault = pg not in frames
        if fault:
            faults += 1
            if None in frames:
                idx = frames.index(None)
            elif algo == "FIFO":
                idx, ptr = ptr, (ptr + 1) % nframes
            elif algo == "LRU":
                idx = min(range(nframes), key=lambda k: last[frames[k]])
            else:  # Optimal
                def nxt(p):
                    try:
                        return refs.index(p, t + 1)
                    except ValueError:
                        return math.inf
                idx = max(range(nframes), key=lambda k: nxt(frames[k]))
            frames[idx] = pg
        last[pg] = t
        cols.append((pg, frames[:], fault))
    return faults, cols


def disk_path(algo, reqs, head, size=200, up=True):
    reqs = list(reqs)
    lo, hi = sorted(r for r in reqs if r < head), sorted(r for r in reqs if r >= head)
    if algo == "FCFS":
        path = [head] + reqs
    elif algo == "SSTF":
        path, pend, cur = [head], reqs[:], head
        while pend:
            nx = min(pend, key=lambda r: abs(r - cur))
            pend.remove(nx); path.append(nx); cur = nx
    elif algo == "SCAN":
        path = [head] + hi + [size - 1] + lo[::-1] if up else [head] + lo[::-1] + [0] + hi
    elif algo == "C-SCAN":
        path = [head] + hi + [size - 1, 0] + lo if up else [head] + lo[::-1] + [0, size - 1] + hi[::-1]
    else:  # LOOK
        path = [head] + hi + lo[::-1] if up else [head] + lo[::-1] + hi
    return path, sum(abs(a - b) for a, b in zip(path, path[1:]))


DISK_ALGOS = ["FCFS", "SSTF", "SCAN", "C-SCAN", "LOOK"]
CODE_CPU = "while True: pass"
CODE_IO = "import time\nwhile True: time.sleep(1)"
CODE_TREE = ("import subprocess, sys, time\n"
             "c = subprocess.Popen([sys.executable, '-c', 'import time\\nwhile True: time.sleep(1)'])\n"
             "while True: time.sleep(1)")


def make_canvas(parent, size):
    fig = Figure(figsize=size, dpi=100, constrained_layout=True)
    cv = FigureCanvasTkAgg(fig, master=parent)
    cv.get_tk_widget().pack(fill="both", expand=True)
    return fig, cv


# =====================================================================
#  GUI
# =====================================================================
class Dashboard(tk.Tk):
    COLUMNS = [("pid", "PID", 70, "e"), ("name", "Name", 200, "w"), ("user", "User", 100, "w"),
               ("status", "State", 80, "w"), ("cpu", "CPU %", 65, "e"), ("mem", "MEM %", 65, "e"),
               ("rss", "Memory", 85, "e"), ("threads", "Threads", 65, "e"), ("nice", "Priority", 65, "e")]

    def __init__(self):
        super().__init__()
        self.title("OS Concepts Dashboard")
        self.geometry("1240x780")
        self.minsize(1000, 640)
        ttk.Style(self).theme_use("clam")
        self.cpu_hist = deque([0.0] * HISTORY, maxlen=HISTORY)
        self.ram_hist = deque([0.0] * HISTORY, maxlen=HISTORY)
        self.swap_hist = deque([0.0] * HISTORY, maxlen=HISTORY)
        self.proc_cache, self.spawned = {}, []
        self.sort_col, self.sort_rev = "cpu", True
        self.last_t, self.last_ctx, self.tick_n = time.time(), psutil.cpu_stats().ctx_switches, 0
        self.last_io = psutil.disk_io_counters()
        self.paused = tk.BooleanVar(value=False)
        psutil.cpu_percent(percpu=True)

        bar = tk.Frame(self, bg="#1f2a44")
        bar.pack(fill="x")
        tk.Label(bar, text="OS Concepts Dashboard", fg="white", bg="#1f2a44",
                 font=("Segoe UI", 16, "bold")).pack(side="left", padx=14, pady=8)
        tk.Label(bar, text=f"{platform.system()} {platform.release()}  |  {NCPU} logical CPUs  |  {platform.node()}",
                 fg="#c9d3ee", bg="#1f2a44", font=("Segoe UI", 10)).pack(side="right", padx=14)

        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=8, pady=8)
        names = ["Overview", "Processes", "Process States & Tree", "CPU Scheduling Lab", "Memory Lab", "Disk Scheduling Lab"]
        self.tabs = []
        for n in names:
            f = ttk.Frame(self.nb)
            self.nb.add(f, text=f"  {n}  ")
            self.tabs.append(f)
        (self.tab_over, self.tab_proc, self.tab_tree, self.tab_cpu, self.tab_mem, self.tab_disk) = self.tabs
        self._build_overview(); self._build_processes(); self._build_tree()
        self._build_cpulab(); self._build_memlab(); self._build_disklab()
        self.run_cpu_lab(); self.run_mem_lab(); self.run_disk_lab()
        self.bind("<<NotebookTabChanged>>", lambda e: self.refresh_current(force=True))
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.tick()

    def current(self):
        return self.nb.nametowidget(self.nb.select())

    # ------------------------------------------------------------ Overview
    def _build_overview(self):
        cards = ttk.Frame(self.tab_over)
        cards.pack(fill="x", pady=(6, 2))
        self.card_vars = {}
        for i, key in enumerate(["CPU", "RAM", "Swap", "Disk", "Processes", "Ctx switches/s", "Load avg", "Uptime"]):
            f = tk.Frame(cards, bg="#f2f4f9", highlightbackground="#d5d9e4", highlightthickness=1)
            f.grid(row=0, column=i, sticky="nsew", padx=3)
            cards.columnconfigure(i, weight=1)
            tk.Label(f, text=key, bg="#f2f4f9", fg="#586079", font=("Segoe UI", 9)).pack(pady=(6, 0))
            v = tk.StringVar(value="--")
            tk.Label(f, textvariable=v, bg="#f2f4f9", fg="#1f2a44", font=("Segoe UI", 12, "bold")).pack(pady=(0, 6))
            self.card_vars[key] = v
        self.fig, self.canvas = make_canvas(self.tab_over, (10, 5.4))
        gs = self.fig.add_gridspec(2, 2)
        self.ax_cpu, self.ax_ram = self.fig.add_subplot(gs[0, 0]), self.fig.add_subplot(gs[0, 1])
        self.ax_core, self.ax_disk = self.fig.add_subplot(gs[1, 0]), self.fig.add_subplot(gs[1, 1])

    def draw_overview(self, percpu, vm, disks):
        x = list(range(-HISTORY + 1, 1))
        a = self.ax_cpu; a.clear()
        a.plot(x, list(self.cpu_hist), color=BLUE, lw=2); a.fill_between(x, list(self.cpu_hist), color=BLUE, alpha=.18)
        a.set(ylim=(0, 100), xlim=(-HISTORY + 1, 0), title="CPU Utilization (%)", xlabel="seconds ago"); a.grid(alpha=.3)
        a = self.ax_ram; a.clear()
        a.plot(x, list(self.ram_hist), color=PURPLE, lw=2, label=f"RAM {fmt_bytes(vm.used)} / {fmt_bytes(vm.total)}")
        a.fill_between(x, list(self.ram_hist), color=PURPLE, alpha=.15)
        a.plot(x, list(self.swap_hist), color=ORANGE, lw=1.5, ls="--", label="Swap")
        a.set(ylim=(0, 100), xlim=(-HISTORY + 1, 0), title="Memory Usage (%)", xlabel="seconds ago")
        a.legend(loc="upper left", fontsize=8); a.grid(alpha=.3)
        a = self.ax_core; a.clear()
        a.bar(range(len(percpu)), percpu, color=[level_color(p) for p in percpu])
        a.set(ylim=(0, 100), title="Per-Core Load (%)", xlabel="core"); a.set_xticks(range(len(percpu)))
        a.tick_params(axis="x", labelsize=7); a.grid(axis="y", alpha=.3)
        a = self.ax_disk; a.clear()
        if disks:
            vals = [d[1] for d in disks]
            a.barh(range(len(disks)), vals, color=[level_color(v) for v in vals])
            a.set_yticks(range(len(disks)))
            a.set_yticklabels([d[0] if len(d[0]) < 20 else "…" + d[0][-18:] for d in disks], fontsize=8)
            a.invert_yaxis()
            for i, d in enumerate(disks):
                a.text(min(d[1] + 1, 70), i, f"{d[1]:.0f}%  ({fmt_bytes(d[2])}/{fmt_bytes(d[3])})", va="center", fontsize=7)
        a.set(xlim=(0, 100), title="Disk Usage by Partition (%)"); a.grid(axis="x", alpha=.3)
        self.canvas.draw_idle()

    @staticmethod
    def read_disks():
        out, seen = [], set()
        for p in psutil.disk_partitions(all=False):
            if p.mountpoint in seen or "cdrom" in p.opts:
                continue
            try:
                u = psutil.disk_usage(p.mountpoint)
            except (PermissionError, OSError):
                continue
            seen.add(p.mountpoint)
            out.append((p.mountpoint, u.percent, u.used, u.total))
        return out[:8]

    # ----------------------------------------------------------- Processes
    def _build_processes(self):
        t = self.tab_proc
        tb = ttk.Frame(t); tb.pack(fill="x", pady=(6, 2))
        ttk.Label(tb, text="Search:").pack(side="left", padx=(4, 2))
        self.search = tk.StringVar()
        self.search.trace_add("write", lambda *a: self.refresh_processes())
        ttk.Entry(tb, textvariable=self.search, width=18).pack(side="left")
        ttk.Checkbutton(tb, text="Pause", variable=self.paused).pack(side="left", padx=8)
        ttk.Button(tb, text="Export CSV", command=self.export_csv).pack(side="right", padx=3)
        ttk.Button(tb, text="Details", command=self.show_details).pack(side="right", padx=3)
        ttk.Button(tb, text="Force Kill", command=lambda: self.kill_selected(True)).pack(side="right", padx=3)
        ttk.Button(tb, text="End Process", command=lambda: self.kill_selected(False)).pack(side="right", padx=3)
        tb2 = ttk.Frame(t); tb2.pack(fill="x", pady=(0, 4))
        ttk.Button(tb2, text="Suspend (SIGSTOP)", command=lambda: self.control("suspend")).pack(side="left", padx=3)
        ttk.Button(tb2, text="Resume (SIGCONT)", command=lambda: self.control("resume")).pack(side="left", padx=3)
        ttk.Label(tb2, text="Priority:").pack(side="left", padx=(14, 2))
        self.prio = ttk.Combobox(tb2, values=["Low", "Normal", "High"], width=8, state="readonly")
        self.prio.set("Low"); self.prio.pack(side="left")
        ttk.Button(tb2, text="Set priority", command=lambda: self.control("priority")).pack(side="left", padx=3)
        mb = ttk.Menubutton(tb2, text="Spawn test process ▾"); menu = tk.Menu(mb, tearoff=0)
        menu.add_command(label="CPU-bound process (busy loop)", command=lambda: self.spawn(CODE_CPU, "CPU-bound"))
        menu.add_command(label="I/O-bound process (sleeps)", command=lambda: self.spawn(CODE_IO, "I/O-bound"))
        menu.add_command(label="Parent + child (process tree)", command=lambda: self.spawn(CODE_TREE, "parent+child"))
        mb["menu"] = menu; mb.pack(side="left", padx=14)
        self.msg = tk.StringVar()
        tk.Label(tb2, textvariable=self.msg, fg="#1c7d45", font=("Segoe UI", 9, "bold")).pack(side="left", padx=6)
        wrap = ttk.Frame(t); wrap.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(wrap, columns=[c[0] for c in self.COLUMNS], show="headings", selectmode="browse")
        for cid, head, w, anc in self.COLUMNS:
            self.tree.heading(cid, text=head, command=lambda c=cid: self.set_sort(c))
            self.tree.column(cid, width=w, anchor=anc, stretch=(cid == "name"))
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True); sb.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", lambda e: self.show_details())
        self.status = tk.StringVar()
        ttk.Label(t, textvariable=self.status).pack(anchor="w", padx=4, pady=3)

    def collect_processes(self):
        rows, alive = [], set(psutil.pids())
        for pid in list(self.proc_cache):
            if pid not in alive:
                del self.proc_cache[pid]
        for pid in alive:
            try:
                p = self.proc_cache.get(pid)
                if p is None:
                    p = self.proc_cache[pid] = psutil.Process(pid)
                    p.cpu_percent(None)
                with p.oneshot():
                    try:
                        user = p.username().split("\\")[-1]
                    except (psutil.AccessDenied, KeyError):
                        user = "?"
                    try:
                        nice = p.nice()
                    except (psutil.AccessDenied, OSError):
                        nice = 0
                    rows.append({"pid": pid, "name": p.name(), "user": user, "status": p.status(),
                                 "cpu": p.cpu_percent(None) / NCPU, "mem": p.memory_percent(),
                                 "rss": p.memory_info().rss, "threads": p.num_threads(), "nice": nice})
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess, OSError):
                continue
        return rows

    def set_sort(self, col):
        self.sort_rev = not self.sort_rev if col == self.sort_col else col in ("cpu", "mem", "rss", "threads")
        self.sort_col = col
        self.refresh_processes()

    def refresh_processes(self):
        if self.current() is not self.tab_proc:
            return
        rows = self.collect_processes()
        q = self.search.get().strip().lower()
        if q:
            rows = [r for r in rows if q in r["name"].lower() or q in str(r["pid"]) or q in r["user"].lower()]
        key = self.sort_col
        rows.sort(key=lambda r: str(r[key]).lower() if isinstance(r[key], str) else r[key], reverse=self.sort_rev)
        existing, wanted = set(self.tree.get_children()), set()
        for idx, r in enumerate(rows):
            iid = str(r["pid"]); wanted.add(iid)
            vals = (r["pid"], r["name"], r["user"], r["status"], f"{r['cpu']:.1f}", f"{r['mem']:.1f}",
                    fmt_bytes(r["rss"]), r["threads"], r["nice"])
            if iid in existing:
                self.tree.item(iid, values=vals)
            else:
                self.tree.insert("", "end", iid=iid, values=vals)
            self.tree.move(iid, "", idx)
        for iid in existing - wanted:
            self.tree.delete(iid)
        running = sum(1 for r in rows if r["status"] == psutil.STATUS_RUNNING)
        self.status.set(f"{len(rows)} processes  |  {running} running  |  {sum(r['threads'] for r in rows)} threads  |  "
                        f"sorted by {key}  |  updated {datetime.now():%H:%M:%S}")

    def selected_pid(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("No selection", "Select a process in the table first.")
            return None
        return int(sel[0])

    def kill_selected(self, force):
        pid = self.selected_pid()
        if pid is None:
            return
        if pid == os.getpid():
            messagebox.showwarning("Blocked", "That is this dashboard itself.")
            return
        try:
            p = psutil.Process(pid); name = p.name()
            if not messagebox.askyesno("Confirm", f"{'Force kill (SIGKILL)' if force else 'Terminate (SIGTERM)'} '{name}' (PID {pid})?"):
                return
            p.kill() if force else p.terminate()
            try:
                p.wait(timeout=2); self.msg.set(f"{name} (PID {pid}) ended")
            except psutil.TimeoutExpired:
                messagebox.showwarning("Still running", "Process ignored the request. Try Force Kill.")
        except psutil.NoSuchProcess:
            self.msg.set("Process already exited")
        except psutil.AccessDenied:
            messagebox.showerror("Access denied", "No permission to end this process.\nRun the dashboard as administrator/root.")
        self.refresh_processes()

    def control(self, action):
        pid = self.selected_pid()
        if pid is None:
            return
        if pid == os.getpid():
            messagebox.showwarning("Blocked", "That is this dashboard itself.")
            return
        try:
            p = psutil.Process(pid)
            if action == "suspend":
                p.suspend(); self.msg.set(f"PID {pid} suspended -> state 'stopped'")
            elif action == "resume":
                p.resume(); self.msg.set(f"PID {pid} resumed")
            else:
                lvl = self.prio.get()
                if os.name == "nt":
                    p.nice({"Low": psutil.BELOW_NORMAL_PRIORITY_CLASS, "Normal": psutil.NORMAL_PRIORITY_CLASS,
                            "High": psutil.ABOVE_NORMAL_PRIORITY_CLASS}[lvl])
                else:
                    p.nice({"Low": 10, "Normal": 0, "High": -5}[lvl])
                self.msg.set(f"PID {pid} priority set to {lvl}")
        except psutil.NoSuchProcess:
            self.msg.set("Process already exited")
        except (psutil.AccessDenied, PermissionError, OSError):
            messagebox.showerror("Access denied", "Not allowed. (Raising priority needs administrator/root.)")
        self.refresh_processes()

    def spawn(self, code, label):
        pr = subprocess.Popen([sys.executable, "-c", code])
        self.spawned.append(pr)
        self.msg.set(f"Spawned {label} process, PID {pr.pid}")

    def show_details(self):
        pid = self.selected_pid()
        if pid is None:
            return
        try:
            p = psutil.Process(pid)
            with p.oneshot():
                info = {"PID": p.pid, "Name": p.name(), "State": p.status(), "Parent PID": p.ppid(),
                        "Created": datetime.fromtimestamp(p.create_time()).strftime("%Y-%m-%d %H:%M:%S"),
                        "Threads": p.num_threads(),
                        "Context switches (vol/invol)": "{} / {}".format(*p.num_ctx_switches()[:2]),
                        "Memory RSS (physical) / VMS (virtual)": f"{fmt_bytes(p.memory_info().rss)} / {fmt_bytes(p.memory_info().vms)}"}
            for label, fn in (("User", p.username), ("Executable", p.exe), ("Working dir", p.cwd),
                              ("Command line", lambda: " ".join(p.cmdline())),
                              ("Open files", lambda: len(p.open_files())), ("Priority (nice)", p.nice)):
                try:
                    info[label] = fn()
                except (psutil.AccessDenied, OSError):
                    info[label] = "access denied"
            try:
                info["Children"] = ", ".join(f"{c.pid}({c.name()})" for c in p.children()) or "none"
            except psutil.Error:
                info["Children"] = "n/a"
        except psutil.NoSuchProcess:
            self.msg.set("Process already exited"); return
        win = tk.Toplevel(self); win.title(f"Process {pid}"); win.geometry("660x380")
        txt = tk.Text(win, wrap="word", font=("Consolas", 10), padx=10, pady=8); txt.pack(fill="both", expand=True)
        txt.insert("1.0", "\n".join(f"{k:<38} {v}" for k, v in info.items())); txt.config(state="disabled")

    def export_csv(self):
        path = filedialog.asksaveasfilename(defaultextension=".csv", initialfile="processes_snapshot.csv",
                                            filetypes=[("CSV", "*.csv")])
        if not path:
            return
        rows = self.collect_processes()
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["PID", "Name", "User", "State", "CPU%", "MEM%", "RSS bytes", "Threads", "Priority"])
            for r in sorted(rows, key=lambda r: -r["cpu"]):
                w.writerow([r["pid"], r["name"], r["user"], r["status"], f"{r['cpu']:.2f}", f"{r['mem']:.2f}",
                            r["rss"], r["threads"], r["nice"]])
        messagebox.showinfo("Exported", f"Saved {len(rows)} processes to\n{path}")

    # ------------------------------------------------ Process States & Tree
    def _build_tree(self):
        t = self.tab_tree
        top = ttk.Frame(t); top.pack(fill="x", pady=(6, 2))
        self.state_cv = tk.Canvas(top, height=165, bg="white", highlightthickness=1, highlightbackground="#d5d9e4")
        self.state_cv.pack(fill="x", padx=4)
        bar = ttk.Frame(t); bar.pack(fill="x", pady=4)
        ttk.Label(bar, text="Process tree (parent -> child, built from PPID):").pack(side="left", padx=4)
        ttk.Button(bar, text="Refresh", command=lambda: self.refresh_tree(True)).pack(side="right", padx=3)
        ttk.Button(bar, text="Locate this dashboard + spawned children", command=self.locate_self).pack(side="right", padx=3)
        wrap = ttk.Frame(t); wrap.pack(fill="both", expand=True)
        self.ptree = ttk.Treeview(wrap, columns=("state", "mem", "threads"), selectmode="browse")
        self.ptree.heading("#0", text="Process (PID)"); self.ptree.column("#0", width=380)
        for c, h, w in (("state", "State", 110), ("mem", "MEM %", 80), ("threads", "Threads", 80)):
            self.ptree.heading(c, text=h); self.ptree.column(c, width=w, anchor="e")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.ptree.yview)
        self.ptree.configure(yscrollcommand=sb.set)
        self.ptree.pack(side="left", fill="both", expand=True); sb.pack(side="right", fill="y")
        self.first_tree = True

    def draw_states(self, counts):
        c = self.state_cv; c.delete("all")
        waiting = sum(counts.get(k, 0) for k in ("sleeping", "disk-sleep", "waiting", "idle", "waking", "parked"))
        boxes = {"new": (20, 60, 150, 110, "NEW", "fork() / CreateProcess", "#eef1f7", None),
                 "run": (250, 60, 430, 110, "READY / RUNNING", "on CPU or in run-queue", "#dff3e6", counts.get("running", 0)),
                 "wait": (560, 15, 760, 65, "WAITING (blocked)", "sleep / I/O / semaphore", "#fdf0d8", waiting),
                 "stop": (560, 105, 760, 155, "STOPPED (suspended)", "SIGSTOP / Suspend", "#f7dede", counts.get("stopped", 0) + counts.get("tracing-stop", 0)),
                 "zomb": (850, 60, 1030, 110, "ZOMBIE / TERMINATED", "exited, parent has not wait()ed", "#e8e0f3", counts.get("zombie", 0))}
        for k, (x1, y1, x2, y2, title, sub, col, n) in boxes.items():
            c.create_rectangle(x1, y1, x2, y2, fill=col, outline="#586079", width=2)
            c.create_text((x1 + x2) / 2, y1 + 14, text=title, font=("Segoe UI", 9, "bold"))
            c.create_text((x1 + x2) / 2, y1 + 32, text=sub, font=("Segoe UI", 7), fill="#586079")
            if n is not None:
                c.create_text(x2 - 8, y1 - 8 if k != "run" else y1 - 10, text=f"{n} procs", anchor="e",
                              font=("Segoe UI", 10, "bold"), fill="#1f2a44")

        def arrow(p, q, label, off=(0, -8)):
            c.create_line(*p, *q, arrow="last", width=2, fill="#586079")
            c.create_text((p[0] + q[0]) / 2 + off[0], (p[1] + q[1]) / 2 + off[1], text=label, font=("Segoe UI", 7))
        arrow((150, 85), (250, 85), "admit")
        arrow((430, 72), (560, 40), "I/O wait / sleep", (-4, -10))
        arrow((560, 55), (430, 95), "I/O done / wake-up", (10, 10))
        arrow((430, 98), (560, 130), "signal / suspend", (-8, 12))
        arrow((760, 85), (850, 85), "exit()", (0, -8))
        c.create_text(340, 140, text="scheduler dispatch / preempt happens inside this box", font=("Segoe UI", 7, "italic"), fill="#586079")

    def refresh_tree(self, force=False):
        if self.current() is not self.tab_tree:
            return
        info = {}
        for p in psutil.process_iter(["pid", "ppid", "name", "status", "memory_percent", "num_threads"]):
            i = p.info
            info[i["pid"]] = i
        counts = {}
        for i in info.values():
            counts[i["status"]] = counts.get(i["status"], 0) + 1
        self.draw_states(counts)
        opened = {iid for iid in self._all_items() if self.ptree.item(iid, "open")}
        sel = self.ptree.selection()
        self.ptree.delete(*self.ptree.get_children())
        kids = {}
        for pid, i in info.items():
            par = i["ppid"] if i["ppid"] in info and i["ppid"] != pid else None
            kids.setdefault(par, []).append(pid)

        def add(pid, parent):
            i = info[pid]
            self.ptree.insert(parent, "end", iid=str(pid), text=f"{i['name']}  ({pid})",
                              values=(i["status"], f"{(i['memory_percent'] or 0):.1f}", i["num_threads"] or 0),
                              open=str(pid) in opened)
            for ch in sorted(kids.get(pid, [])):
                add(ch, str(pid))
        stack = sorted(kids.get(None, []))
        for r in stack:
            add(r, "")
        for s in sel:
            if self.ptree.exists(s):
                self.ptree.selection_set(s)
        if self.first_tree:
            self.first_tree = False
            self.locate_self()

    def _all_items(self, parent=""):
        out = []
        for c in self.ptree.get_children(parent):
            out.append(c); out += self._all_items(c)
        return out

    def locate_self(self):
        iid = str(os.getpid())
        if not self.ptree.exists(iid):
            return
        p = self.ptree.parent(iid)
        while p:
            self.ptree.item(p, open=True); p = self.ptree.parent(p)
        self.ptree.item(iid, open=True)
        self.ptree.selection_set(iid); self.ptree.see(iid)

    # --------------------------------------------------- CPU Scheduling Lab
    def _build_cpulab(self):
        left = ttk.Frame(self.tab_cpu); left.pack(side="left", fill="y", padx=6, pady=6)
        ttk.Label(left, text="Scheduling algorithm:").pack(anchor="w")
        self.algo = ttk.Combobox(left, values=ALGOS, state="readonly", width=34)
        self.algo.current(5); self.algo.pack(fill="x")
        row = ttk.Frame(left); row.pack(fill="x", pady=4)
        ttk.Label(row, text="Time quantum (Round Robin):").pack(side="left")
        self.quantum = tk.IntVar(value=2)
        ttk.Spinbox(row, from_=1, to=20, width=4, textvariable=self.quantum).pack(side="left", padx=6)
        ttk.Button(left, text="Load workload from LIVE processes", command=self.load_live).pack(fill="x", pady=3)
        ttk.Label(left, text="Workload (editable):   name  arrival  burst  priority (1 = highest)").pack(anchor="w")
        self.work = tk.Text(left, height=8, width=46, font=("Consolas", 9))
        self.work.pack(fill="x")
        self.work.insert("1.0", "P1 0 8 3\nP2 1 4 1\nP3 2 9 4\nP4 3 5 2")
        ttk.Button(left, text="Run scheduler", command=self.run_cpu_lab).pack(fill="x", pady=4)
        cols = ("id", "name", "at", "bt", "pr", "ct", "tat", "wt")
        self.cpu_tree = ttk.Treeview(left, columns=cols, show="headings", height=9)
        for c, w in zip(cols, (35, 120, 35, 35, 35, 35, 40, 35)):
            self.cpu_tree.heading(c, text=c.upper()); self.cpu_tree.column(c, width=w, anchor="center")
        self.cpu_tree.pack(fill="x")
        self.cpu_sum = tk.StringVar()
        ttk.Label(left, textvariable=self.cpu_sum, wraplength=400, justify="left", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=4)
        ttk.Label(left, text="AT=arrival  BT=burst  PR=priority  CT=completion\nTAT=CT-AT   WT=TAT-BT", foreground="#586079").pack(anchor="w")
        right = ttk.Frame(self.tab_cpu); right.pack(side="left", fill="both", expand=True)
        self.cfig, self.ccanvas = make_canvas(right, (8, 6))

    def load_live(self):
        wl = live_workload()
        if not wl:
            messagebox.showinfo("No data", "Could not read live process times.")
            return
        self.work.delete("1.0", "end")
        self.work.insert("1.0", "\n".join(f"{n} {a} {b} {p}" for n, a, b, p in wl))
        self.run_cpu_lab()

    def parse_workload(self):
        procs = []
        for ln in self.work.get("1.0", "end").splitlines():
            if not ln.strip():
                continue
            tok = ln.split()
            try:
                at, bt, pr = int(tok[-3]), int(tok[-2]), int(tok[-1])
                name = "_".join(tok[:-3]) or f"P{len(procs) + 1}"
            except (ValueError, IndexError):
                raise ValueError(f"Bad line: '{ln}'\nUse:  name  arrival  burst  priority")
            if bt <= 0 or at < 0:
                raise ValueError(f"Burst must be > 0 and arrival >= 0:  '{ln}'")
            procs.append({"id": f"P{len(procs) + 1}", "name": name, "at": at, "bt": bt, "pr": pr})
        if not procs:
            raise ValueError("Enter at least one process.")
        return procs

    def run_cpu_lab(self):
        try:
            procs = self.parse_workload()
        except ValueError as e:
            messagebox.showerror("Input error", str(e)); return
        algo, q = self.algo.get(), max(1, self.quantum.get())
        res = {a: simulate(procs, a, q) for a in ALGOS}
        gantt, ct = res[algo]
        rows, awt, atat, cs = metrics(procs, ct, gantt)
        self.cpu_tree.delete(*self.cpu_tree.get_children())
        for p, (c, tat, wt) in zip(procs, rows):
            self.cpu_tree.insert("", "end", values=(p["id"], p["name"][:16], p["at"], p["bt"], p["pr"], c, tat, wt))
        self.cpu_sum.set(f"{algo}:  avg waiting = {awt:.2f}   avg turnaround = {atat:.2f}   context switches = {cs}")
        f = self.cfig; f.clear()
        ax1, ax2 = f.add_subplot(2, 1, 1), f.add_subplot(2, 1, 2)
        ticks = {0}
        for i, s, e in gantt:
            ax1.broken_barh([(s, e - s)], (0, 1), facecolors=COLORS[i % len(COLORS)], edgecolor="white")
            if e - s >= 1:
                ax1.text((s + e) / 2, .5, procs[i]["id"], ha="center", va="center", color="white", fontsize=9, fontweight="bold")
            ticks.update((s, e))
        end = max(e for _, _, e in gantt)
        ax1.set(xlim=(0, end), ylim=(0, 1), yticks=[], title=f"Gantt chart - {algo}")
        ax1.set_xticks(sorted(ticks)); ax1.tick_params(axis="x", labelsize=7)
        names = [SHORT[a] for a in ALGOS]
        wts, tats = [], []
        for a in ALGOS:
            g, c = res[a]; _, w, t, _ = metrics(procs, c, g); wts.append(w); tats.append(t)
        xs = range(len(ALGOS))
        ax2.bar([x - .2 for x in xs], wts, .4, label="avg waiting", color=BLUE)
        ax2.bar([x + .2 for x in xs], tats, .4, label="avg turnaround", color=ORANGE)
        ax2.set_xticks(list(xs)); ax2.set_xticklabels(names)
        ax2.set(title="Algorithm comparison (same workload)"); ax2.legend(fontsize=8); ax2.grid(axis="y", alpha=.3)
        for x, w in zip(xs, wts):
            ax2.text(x - .2, w, f"{w:.1f}", ha="center", va="bottom", fontsize=7)
        self.ccanvas.draw_idle()

    # ------------------------------------------------------------ Memory Lab
    def _build_memlab(self):
        t = self.tab_mem
        self.vm_var = tk.StringVar()
        tk.Label(t, textvariable=self.vm_var, bg="#f2f4f9", fg="#1f2a44", anchor="w", padx=8, pady=5,
                 font=("Segoe UI", 9, "bold")).pack(fill="x", padx=4, pady=(6, 2))
        ctl = ttk.Frame(t); ctl.pack(fill="x", pady=4)
        ttk.Label(ctl, text="Page-reference string:").pack(side="left", padx=4)
        self.refs = tk.StringVar(value="7 0 1 2 0 3 0 4 2 3 0 3 2 1 2 0 1 7 0 1")
        ttk.Entry(ctl, textvariable=self.refs, width=46).pack(side="left")
        ttk.Label(ctl, text="Frames:").pack(side="left", padx=(10, 2))
        self.frames = tk.IntVar(value=3)
        ttk.Spinbox(ctl, from_=1, to=10, width=4, textvariable=self.frames).pack(side="left")
        self.pr_algo = ttk.Combobox(ctl, values=["FIFO", "LRU", "Optimal"], state="readonly", width=9)
        self.pr_algo.current(1); self.pr_algo.pack(side="left", padx=8)
        ttk.Button(ctl, text="Run", command=self.run_mem_lab).pack(side="left", padx=2)
        ttk.Button(ctl, text="Belady's anomaly demo", command=self.belady).pack(side="left", padx=2)
        mid = ttk.Frame(t); mid.pack(fill="both", expand=True)
        left = ttk.Frame(mid); left.pack(side="left", fill="both", expand=True)
        self.mem_text = tk.Text(left, height=12, wrap="none", font=("Consolas", 10))
        self.mem_text.pack(fill="x", padx=4)
        ttk.Label(left, text="Physical (RSS) vs virtual (VMS) memory of the biggest processes:").pack(anchor="w", padx=4, pady=(6, 0))
        self.mem_tree = ttk.Treeview(left, columns=("pid", "name", "rss", "vms"), show="headings", height=8)
        for c, h, w in (("pid", "PID", 60), ("name", "Name", 200), ("rss", "RSS (in RAM)", 110), ("vms", "VMS (virtual)", 110)):
            self.mem_tree.heading(c, text=h); self.mem_tree.column(c, width=w, anchor="e" if c != "name" else "w")
        self.mem_tree.pack(fill="both", expand=True, padx=4, pady=4)
        right = ttk.Frame(mid); right.pack(side="left", fill="both", expand=True)
        self.mfig, self.mcanvas = make_canvas(right, (6, 4.6))

    def parse_refs(self):
        try:
            refs = [int(x) for x in self.refs.get().replace(",", " ").split()]
        except ValueError:
            raise ValueError("Reference string must contain integers, e.g. 7 0 1 2 0 3")
        if not refs:
            raise ValueError("Enter a reference string.")
        return refs

    def run_mem_lab(self):
        try:
            refs = self.parse_refs()
        except ValueError as e:
            messagebox.showerror("Input error", str(e)); return
        n, algo = max(1, self.frames.get()), self.pr_algo.get()
        faults, cols = page_replace(refs, n, algo)
        w = 3
        lines = ["Ref  " + "".join(f"{p:>{w}}" for p, _, _ in cols)]
        for k in range(n):
            lines.append(f"F{k + 1:<4}" + "".join(f"{(c[1][k] if c[1][k] is not None else '-'):>{w}}" for c in cols))
        lines.append("     " + "".join(f"{'F' if c[2] else 'H':>{w}}" for c in cols))
        lines += ["", f"{algo}: page faults = {faults}   hits = {len(refs) - faults}   hit ratio = {(len(refs) - faults) / len(refs):.2%}",
                  "F = page fault (page loaded from disk), H = hit (already in RAM)"]
        self.mem_text.config(state="normal"); self.mem_text.delete("1.0", "end")
        self.mem_text.insert("1.0", "\n".join(lines)); self.mem_text.config(state="disabled")
        f = self.mfig; f.clear(); ax = f.add_subplot(111)
        names = ["FIFO", "LRU", "Optimal"]
        vals = [page_replace(refs, n, a)[0] for a in names]
        bars = ax.bar(names, vals, color=[BLUE if a != algo else ORANGE for a in names])
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, v, str(v), ha="center", va="bottom")
        ax.set(title=f"Page faults, {n} frames (selected = orange)", ylabel="page faults"); ax.grid(axis="y", alpha=.3)
        self.mcanvas.draw_idle()

    def belady(self):
        refs = [1, 2, 3, 4, 1, 2, 5, 1, 2, 3, 4, 5]
        fr = list(range(1, 8))
        fifo = [page_replace(refs, k, "FIFO")[0] for k in fr]
        lru = [page_replace(refs, k, "LRU")[0] for k in fr]
        f = self.mfig; f.clear(); ax = f.add_subplot(111)
        ax.plot(fr, fifo, "o-", color=RED, label="FIFO"); ax.plot(fr, lru, "s--", color=GREEN, label="LRU")
        ax.set(title="Belady's anomaly: more frames, MORE faults (FIFO)", xlabel="number of frames", ylabel="page faults")
        ax.legend(); ax.grid(alpha=.3)
        self.mcanvas.draw_idle()
        self.mem_text.config(state="normal"); self.mem_text.delete("1.0", "end")
        self.mem_text.insert("1.0", "Reference string: " + " ".join(map(str, refs)) + "\n\n" +
                             "\n".join(f"{k} frames:  FIFO = {a:>2} faults   LRU = {b:>2} faults" for k, a, b in zip(fr, fifo, lru)) +
                             f"\n\nFIFO with 3 frames = {fifo[2]} faults, with 4 frames = {fifo[3]} faults.\n"
                             "More memory gave MORE faults: this is Belady's anomaly.\nLRU is a stack algorithm and never shows it.")
        self.mem_text.config(state="disabled")

    def refresh_memory(self):
        rows = []
        for p in psutil.process_iter(["pid", "name", "memory_info"]):
            try:
                m = p.info["memory_info"]
                if m:
                    rows.append((p.info["pid"], p.info["name"], m.rss, m.vms))
            except Exception:
                continue
        rows.sort(key=lambda r: -r[2])
        self.mem_tree.delete(*self.mem_tree.get_children())
        for pid, name, rss, vms in rows[:8]:
            self.mem_tree.insert("", "end", values=(pid, name, fmt_bytes(rss), fmt_bytes(vms)))

    # ------------------------------------------------- Disk Scheduling Lab
    def _build_disklab(self):
        t = self.tab_disk
        self.io_var = tk.StringVar()
        tk.Label(t, textvariable=self.io_var, bg="#f2f4f9", fg="#1f2a44", anchor="w", padx=8, pady=5,
                 font=("Segoe UI", 9, "bold")).pack(fill="x", padx=4, pady=(6, 2))
        ctl = ttk.Frame(t); ctl.pack(fill="x", pady=4)
        ttk.Label(ctl, text="Request queue (cylinders):").pack(side="left", padx=4)
        self.dq = tk.StringVar(value="98 183 37 122 14 124 65 67")
        ttk.Entry(ctl, textvariable=self.dq, width=34).pack(side="left")
        ttk.Label(ctl, text="Head:").pack(side="left", padx=(10, 2))
        self.dhead = tk.IntVar(value=53); ttk.Entry(ctl, textvariable=self.dhead, width=5).pack(side="left")
        ttk.Label(ctl, text="Disk size:").pack(side="left", padx=(10, 2))
        self.dsize = tk.IntVar(value=200); ttk.Entry(ctl, textvariable=self.dsize, width=5).pack(side="left")
        self.ddir = ttk.Combobox(ctl, values=["Towards higher", "Towards lower"], state="readonly", width=14)
        self.ddir.current(0); self.ddir.pack(side="left", padx=8)
        self.dalgo = ttk.Combobox(ctl, values=DISK_ALGOS, state="readonly", width=8)
        self.dalgo.current(2); self.dalgo.pack(side="left")
        ttk.Button(ctl, text="Run", command=self.run_disk_lab).pack(side="left", padx=8)
        self.disk_sum = tk.StringVar()
        ttk.Label(t, textvariable=self.disk_sum, font=("Segoe UI", 9, "bold"), wraplength=1100).pack(anchor="w", padx=6)
        self.dfig, self.dcanvas = make_canvas(t, (10, 5))

    def run_disk_lab(self):
        try:
            reqs = [int(x) for x in self.dq.get().replace(",", " ").split()]
            head, size = self.dhead.get(), self.dsize.get()
            assert reqs and size > 1 and all(0 <= r < size for r in reqs) and 0 <= head < size
        except Exception:
            messagebox.showerror("Input error", "Use integers; every request and the head must be between 0 and disk size - 1.")
            return
        up, algo = self.ddir.get().startswith("Towards higher"), self.dalgo.get()
        path, total = disk_path(algo, reqs, head, size, up)
        self.disk_sum.set(f"{algo}: head movement = {' -> '.join(map(str, path))}     TOTAL SEEK = {total} cylinders")
        f = self.dfig; f.clear()
        ax1, ax2 = f.add_subplot(1, 2, 1), f.add_subplot(1, 2, 2)
        ax1.plot(path, range(len(path)), "o-", color=BLUE)
        for k, c in enumerate(path):
            ax1.annotate(str(c), (c, k), textcoords="offset points", xytext=(5, 4), fontsize=7)
        ax1.set(xlim=(0, size - 1), title=f"{algo} head movement (total {total})", xlabel="cylinder", ylabel="service order")
        ax1.invert_yaxis(); ax1.xaxis.set_label_position("top"); ax1.xaxis.tick_top(); ax1.grid(alpha=.3)
        totals = [disk_path(a, reqs, head, size, up)[1] for a in DISK_ALGOS]
        bars = ax2.bar(DISK_ALGOS, totals, color=[ORANGE if a == algo else BLUE for a in DISK_ALGOS])
        for b, v in zip(bars, totals):
            ax2.text(b.get_x() + b.get_width() / 2, v, str(v), ha="center", va="bottom", fontsize=8)
        ax2.set(title="Total seek distance (lower is better)", ylabel="cylinders"); ax2.grid(axis="y", alpha=.3)
        self.dcanvas.draw_idle()

    # ----------------------------------------------------------- main loop
    def refresh_current(self, force=False):
        cur = self.current()
        if cur is self.tab_proc:
            self.refresh_processes()
        elif cur is self.tab_tree:
            self.refresh_tree(force)
        elif cur is self.tab_mem:
            self.refresh_memory()

    def tick(self):
        now = time.time(); dt = max(now - self.last_t, 1e-6); self.last_t = now
        percpu = psutil.cpu_percent(percpu=True); total = sum(percpu) / len(percpu)
        vm, sw = psutil.virtual_memory(), psutil.swap_memory()
        ctx = psutil.cpu_stats().ctx_switches; rate = (ctx - self.last_ctx) / dt; self.last_ctx = ctx
        disks = self.read_disks()
        self.cpu_hist.append(total); self.ram_hist.append(vm.percent); self.swap_hist.append(sw.percent)
        try:
            load = "/".join(f"{x:.2f}" for x in psutil.getloadavg())
        except (AttributeError, OSError):
            load = "n/a"
        cv = self.card_vars
        cv["CPU"].set(f"{total:.1f}%"); cv["RAM"].set(f"{vm.percent:.1f}%  ({fmt_bytes(vm.used)})")
        cv["Swap"].set(f"{sw.percent:.1f}%"); cv["Disk"].set(f"{disks[0][1] if disks else 0:.1f}%")
        cv["Processes"].set(str(len(psutil.pids()))); cv["Ctx switches/s"].set(f"{rate:,.0f}")
        cv["Load avg"].set(load); cv["Uptime"].set(fmt_uptime(time.time() - psutil.boot_time()))
        self.vm_var.set(f"RAM used {fmt_bytes(vm.used)} / {fmt_bytes(vm.total)}   |   available {fmt_bytes(vm.available)}   |   "
                        f"swap (virtual memory on disk) used {fmt_bytes(sw.used)} / {fmt_bytes(sw.total)}   |   "
                        f"swapped in {fmt_bytes(sw.sin)}  out {fmt_bytes(sw.sout)}")
        io = psutil.disk_io_counters()
        if io and self.last_io:
            self.io_var.set(f"Live disk I/O:  read {(io.read_bytes - self.last_io.read_bytes) / dt / 1048576:.2f} MB/s   "
                            f"write {(io.write_bytes - self.last_io.write_bytes) / dt / 1048576:.2f} MB/s   |   "
                            f"total reads {io.read_count:,}  writes {io.write_count:,}")
        else:
            self.io_var.set("Live disk I/O counters not available on this system")
        self.last_io = io

        cur = self.current()
        if cur is self.tab_over:
            self.draw_overview(percpu, vm, disks)
        elif not self.paused.get() and self.tick_n % 2 == 0:
            self.refresh_current()
        self.tick_n += 1
        self.after(REFRESH_MS, self.tick)

    def on_close(self):
        for pr in self.spawned:
            try:
                parent = psutil.Process(pr.pid)
                for ch in parent.children(recursive=True):
                    ch.kill()
                parent.kill()
            except psutil.Error:
                pass
        self.destroy()


if __name__ == "__main__":
    Dashboard().mainloop()