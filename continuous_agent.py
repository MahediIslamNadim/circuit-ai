#!/usr/bin/env python3
"""
Circuit AI — 24/7 Continuous Development Agent
Runs forever, performs development tasks in loops.
"""
import subprocess
import time
import os
import json
import datetime
import sys

PROJECT_DIR = "/home/Nadim/project/circuit-ai"
LOG_FILE = "/tmp/circuit_ai_agent.log"
STATE_FILE = "/tmp/circuit_ai_agent.state.json"

def log(msg):
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    with open(LOG_FILE, "a") as f:
        f.write(line + "\n")

def run_cmd(cmd, cwd=None, timeout=60):
    try:
        result = subprocess.run(
            cmd, shell=True, cwd=cwd or PROJECT_DIR,
            capture_output=True, text=True, timeout=timeout
        )
        return result.returncode, result.stdout, result.stderr
    except subprocess.TimeoutExpired:
        return -1, "", "timeout"
    except Exception as e:
        return -1, "", str(e)

def check_backend():
    """Check if backend is running"""
    code, out, err = run_cmd("curl -s -o /dev/null -w '%{http_code}' http://localhost:8000/", timeout=5)
    return code == 200

def check_frontend():
    """Check if frontend is running"""
    code, out, err = run_cmd("curl -s -o /dev/null -w '%{http_code}' http://localhost:3000/", timeout=5)
    return code == 200

def restart_backend():
    """Restart backend service"""
    log("Restarting backend...")
    run_cmd("pkill -f 'python3 main.py'", timeout=5)
    time.sleep(2)
    run_cmd(
        "cd /home/Nadim/project/circuit-ai/backend && source venv/bin/activate && PYTHONPATH=. python3 main.py > /tmp/circuit_ai_backend.log 2>&1 &",
        timeout=10
    )
    time.sleep(3)
    if check_backend():
        log("✅ Backend restarted successfully")
        return True
    else:
        log("❌ Backend restart failed")
        return False

def restart_frontend():
    """Restart frontend service"""
    log("Restarting frontend...")
    run_cmd("pkill -f 'next dev'", timeout=5)
    time.sleep(2)
    run_cmd(
        "cd /home/Nadim/project/circuit-ai/frontend && npm run dev > /tmp/circuit_ai_frontend.log 2>&1 &",
        timeout=10
    )
    time.sleep(5)
    if check_frontend():
        log("✅ Frontend restarted successfully")
        return True
    else:
        log("❌ Frontend restart failed")
        return False

def run_backend_tests():
    """Run backend pytest"""
    log("Running backend tests...")
    code, out, err = run_cmd(
        "cd /home/Nadim/project/circuit-ai/backend && source venv/bin/activate && PYTHONPATH=. pytest -q 2>&1 | tail -10",
        timeout=120
    )
    if code == 0:
        log(f"✅ Backend tests passed")
    else:
        log(f"⚠️ Backend tests failed:\n{out}\n{err}")
    return code == 0

def run_frontend_build():
    """Run frontend build check"""
    log("Running frontend build check...")
    code, out, err = run_cmd(
        "cd /home/Nadim/project/circuit-ai/frontend && npx tsc --noEmit 2>&1 | head -20",
        timeout=60
    )
    if "error" not in out.lower():
        log("✅ Frontend TypeScript OK")
    else:
        log(f"⚠️ Frontend TypeScript errors:\n{out}")
    return code == 0

def check_api_health():
    """Check API endpoints"""
    log("Checking API health...")
    endpoints = [
        ("GET", "http://localhost:8000/", 200),
        ("GET", "http://localhost:8000/docs", 200),
        ("GET", "http://localhost:8000/api/v2/components/STM32F405RGT6/fetch", 200),
    ]
    all_ok = True
    for method, url, expected in endpoints:
        code, out, err = run_cmd(f"curl -s -o /dev/null -w '%{{http_code}}' {url}", timeout=10)
        if code == expected:
            log(f"  ✅ {method} {url} → {code}")
        else:
            log(f"  ❌ {method} {url} → {code} (expected {expected})")
            all_ok = False
    return all_ok

def check_database():
    """Check database health"""
    log("Checking database...")
    code, out, err = run_cmd(
        "cd /home/Nadim/project/circuit-ai/backend && source venv/bin/activate && PYTHONPATH=. python3 -c \"from db import get_db; conn=get_db(); c=conn.cursor(); c.execute('SELECT name FROM sqlite_master WHERE type=\\'table\\''); print([r[0] for r in c.fetchall()])\"",
        timeout=10
    )
    if code == 0:
        log(f"✅ Database OK: {out.strip()}")
    else:
        log(f"❌ Database error: {err}")
    return code == 0

def git_commit_changes():
    """Commit any pending changes"""
    log("Checking for changes to commit...")
    code, out, err = run_cmd("git status --porcelain", timeout=10)
    if out.strip():
        log(f"Changes found, committing...")
        run_cmd('git add -A', timeout=10)
        run_cmd('git commit -m "auto: dev agent changes" 2>&1', timeout=10)
        log("✅ Changes committed")
    else:
        log("No changes to commit")

def generate_status_report():
    """Generate a status report"""
    report = {
        "timestamp": datetime.datetime.now().isoformat(),
        "backend_running": check_backend(),
        "frontend_running": check_frontend(),
        "api_healthy": check_api_health(),
        "database_healthy": check_database(),
    }
    
    # Save state
    with open(STATE_FILE, "w") as f:
        json.dump(report, f, indent=2)
    
    log(f"📊 Status: Backend={'✅' if report['backend_running'] else '❌'} "
        f"Frontend={'✅' if report['frontend_running'] else '❌'} "
        f"API={'✅' if report['api_healthy'] else '❌'} "
        f"DB={'✅' if report['database_healthy'] else '❌'}")
    
    return report

def development_task():
    """Perform one development task"""
    tasks = [
        "Check services and restart if needed",
        "Run backend tests",
        "Run frontend TypeScript check",
        "Check API health",
        "Check database health",
        "Commit changes",
    ]
    
    # Pick a task based on time
    hour = datetime.datetime.now().hour
    task_index = hour % len(tasks)
    task = tasks[task_index]
    
    log(f"🔧 Development task: {task}")
    
    if not check_backend():
        restart_backend()
    
    if not check_frontend():
        restart_frontend()
    
    if task == "Run backend tests":
        run_backend_tests()
    elif task == "Run frontend TypeScript check":
        run_frontend_build()
    elif task == "Check API health":
        check_api_health()
    elif task == "Check database health":
        check_database()
    elif task == "Commit changes":
        git_commit_changes()

def main():
    log("🚀 Circuit AI — 24/7 Continuous Development Agent Started")
    log(f"Project: {PROJECT_DIR}")
    log("=" * 60)
    
    # Initial check
    generate_status_report()
    
    cycle = 0
    while True:
        cycle += 1
        log(f"\n🔄 Development Cycle #{cycle}")
        log("-" * 40)
        
        try:
            # Always check services first
            if not check_backend():
                log("⚠️ Backend is down!")
                restart_backend()
            
            if not check_frontend():
                log("⚠️ Frontend is down!")
                restart_frontend()
            
            # Perform a development task
            development_task()
            
            # Generate report every 5 cycles
            if cycle % 5 == 0:
                generate_status_report()
            
        except Exception as e:
            log(f"❌ Error in cycle {cycle}: {e}")
        
        # Wait before next cycle (30 minutes)
        log(f"⏰ Next cycle in 30 minutes...")
        time.sleep(1800)  # 30 minutes

if __name__ == "__main__":
    main()
