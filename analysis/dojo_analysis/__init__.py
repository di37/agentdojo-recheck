"""Offline analysis of AgentDojo run logs.

Modules, one per concern:

    config          experiment settings and the paper's printed numbers
    run_logs        reading the benchmark's JSON run logs
    proportions     rates, confidence intervals and paired comparisons
    defense_metrics utility and attack-success metrics per defense
    tool_relation   how a user task's tools relate to an attack's tools
    tool_filter     why the tool-filter defense blocks or misses an attack
    paper_check     the paper's numbers compared with the logs
    reporting       text and CSV output
    live_samples    counts over repeated live runs of one security case
    gui_data        the data file the explainer page in gui/ reads
    injections      finding the planted text in a logged conversation
    tool_output     reading a tool's output as rows
    slide_deck      joining the slide deck into one self-contained file
    plots           the utility-versus-attack-success chart
"""
