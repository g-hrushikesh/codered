# NexTrace (minimum prototype)
## Run on Windows (VS Code terminal, PowerShell, inside this folder)
    py -m pip install -r requirements.txt
    $env:GEMINI_API_KEY="your-key"      # from https://aistudio.google.com/api-keys
    py -m streamlit run app_v2.py
    py evaluate.py          # 20 tests, no AI
    py evaluate.py --ai     # 20 tests with Gemini
If the model name is rejected, set $env:GEMINI_MODEL to one listed in AI Studio. Never put the key in the code.

## What is real and what is simulated
Services are logical (Python in one process). Faults are real: a failing SQLite connection, a CPU busy loop, a code bug. 2% random timeouts add noise. Latency and errors are measured.

## Method
4 conditions x 5 runs, random fault severity, fixed seeds. Detection: error rate > 10% or median latency > 20 ms.
Root cause accuracy counts only detected incidents. Check evidence accuracy by hand in ai_reports.json.

## Limits
Small synthetic test set, rules written by the same team as the faults, no OpenTelemetry, Prometheus or Docker yet.

## Demo
normal -> database (severity 0.8) -> Investigate -> normal (recovery).
