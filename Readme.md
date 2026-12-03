# OS Concepts Dashboard (upgraded)
Python + psutil + Tkinter + Matplotlib.   Run:  pip install -r requirements.txt  then  python osdash.py

| Tab | OS syllabus unit | What it shows |
|---|---|---|
| Overview | Resource management | Live CPU, RAM/swap, per-core load, disk usage, context switches/s, load average |
| Processes | Process management | Process table, End/Force kill, Suspend (SIGSTOP) / Resume (SIGCONT), change priority, spawn CPU-bound / I/O-bound / parent+child test processes |
| Process States & Tree | Process states, fork/parent-child | Live 5-state diagram (New, Ready/Running, Waiting, Stopped, Zombie) with real counts + PPID process tree |
| CPU Scheduling Lab | CPU scheduling | FCFS, SJF, SRTF, Priority (both), Round Robin on a workload built from LIVE processes; Gantt chart, CT/TAT/WT, context switches, algorithm comparison |
| Memory Lab | Virtual memory, paging | FIFO / LRU / Optimal page replacement with frame table, hit ratio, Belady's anomaly demo, RSS vs VMS of real processes, swap in/out |
| Disk Scheduling Lab | Disk management | FCFS, SSTF, SCAN, C-SCAN, LOOK head-movement plot and total-seek comparison, live disk I/O |

Verified against textbook answers: SRTF avg wait 6.5, RR(q=4) 5.67, page faults FIFO/LRU/OPT = 15/12/9, disk seek FCFS/SSTF/SCAN/C-SCAN/LOOK = 640/236/331/382/299.

## Viva demo (5 min)
1. Processes -> Spawn test process -> CPU-bound, I/O-bound, Parent+child.
2. Select the CPU-bound one -> Suspend -> state becomes "stopped"; Resume.
3. Process States & Tree -> "Locate this dashboard + spawned children" -> parent/child tree (fork).
4. CPU Scheduling Lab -> Load workload from LIVE processes -> switch algorithms, explain the Gantt chart and comparison.
5. Memory Lab -> Run FIFO/LRU/Optimal -> Belady's anomaly demo.
6. Disk Scheduling Lab -> compare SCAN vs SSTF.

Notes: on Windows most processes report "running"/"stopped" only; Linux shows sleeping/zombie/etc. Raising priority may need administrator/root.