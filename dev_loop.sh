#!/bin/bash
# Circuit AI — 24/7 Development Loop Script
# Run this: chmod +x dev_loop.sh && ./dev_loop.sh

PROJECT_DIR="/home/Nadim/project/circuit-ai"
LOG_DIR="/tmp/circuit_ai_logs"
mkdir -p $LOG_DIR

echo "🚀 Circuit AI — 24/7 Development Loop Started"
echo "Time: $(date)"
echo "=============================================="

# Function to check and restart services
check_services() {
    # Check backend
    if ! curl -s http://localhost:8000/ > /dev/null 2>&1; then
        echo "⚠️ Backend down! Restarting..."
        cd $PROJECT_DIR/backend
        source venv/bin/activate
        PYTHONPATH=. python3 main.py > $LOG_DIR/backend.log 2>&1 &
        sleep 3
        echo "✅ Backend restarted"
    else
        echo "✅ Backend running"
    fi

    # Check frontend
    if ! curl -s http://localhost:3000/ > /dev/null 2>&1; then
        echo "⚠️ Frontend down! Restarting..."
        cd $PROJECT_DIR/frontend
        npm run dev > $LOG_DIR/frontend.log 2>&1 &
        sleep 5
        echo "✅ Frontend restarted"
    else
        echo "✅ Frontend running"
    fi
}

# Function to run tests
run_tests() {
    echo "🧪 Running tests..."
    
    # Backend tests
    cd $PROJECT_DIR/backend
    source venv/bin/activate
    TEST_RESULT=$(PYTHONPATH=. pytest -q 2>&1 | tail -5)
    echo "Backend tests: $TEST_RESULT"
    
    # Frontend build test
    cd $PROJECT_DIR/frontend
    BUILD_RESULT=$(npm run build 2>&1 | tail -3)
    echo "Frontend build: $BUILD_RESULT"
}

# Function to check for errors
check_errors() {
    echo "🔍 Checking for errors..."
    
    # TypeScript errors
    cd $PROJECT_DIR/frontend
    TS_ERRORS=$(npx tsc --noEmit 2>&1 | grep -c "error" || echo "0")
    if [ "$TS_ERRORS" -gt "0" ]; then
        echo "⚠️ TypeScript errors found: $TS_ERRORS"
    else
        echo "✅ No TypeScript errors"
    fi
    
    # Backend errors
    if grep -q "ERROR\|Error\|error" $LOG_DIR/backend.log 2>/dev/null; then
        echo "⚠️ Backend errors found"
        grep "ERROR\|Error" $LOG_DIR/backend.log | tail -3
    else
        echo "✅ No backend errors"
    fi
}

# Function to update component library
update_components() {
    echo "📦 Checking component library..."
    cd $PROJECT_DIR/backend
    source venv/bin/activate
    
    COMPONENT_COUNT=$(python3 -c "
from db import get_db
conn = get_db()
c = conn.cursor()
c.execute('SELECT COUNT(*) FROM components')
print(c.fetchone()[0])
" 2>/dev/null)
    
    echo "Components in DB: $COMPONENT_COUNT"
}

# Function to generate status report
generate_report() {
    echo ""
    echo "📊 === STATUS REPORT ==="
    echo "Time: $(date)"
    echo ""
    
    # Service status
    echo "Services:"
    curl -s http://localhost:8000/ > /dev/null 2>&1 && echo "  ✅ Backend: Running" || echo "  ❌ Backend: Down"
    curl -s http://localhost:3000/ > /dev/null 2>&1 && echo "  ✅ Frontend: Running" || echo "  ❌ Frontend: Down"
    echo ""
    
    # DB status
    cd $PROJECT_DIR/backend
    source venv/bin/activate
    python3 -c "
from db import get_db
conn = get_db()
c = conn.cursor()
c.execute('SELECT name FROM sqlite_master WHERE type=\"table\"')
tables = c.fetchall()
print('Database:')
for t in tables:
    c.execute(f'SELECT COUNT(*) FROM {t[0]}')
    count = c.fetchone()[0]
    print(f'  {t[0]}: {count} rows')
" 2>/dev/null
    echo ""
    
    # Recent activity
    echo "Recent API calls:"
    grep "GET\|POST" $LOG_DIR/backend.log 2>/dev/null | tail -5 || echo "  No recent activity"
    echo ""
    
    echo "========================"
    echo ""
}

# Main loop
while true; do
    echo ""
    echo "🔄 Development Loop — $(date)"
    echo "================================"
    
    # Step 1: Check services
    check_services
    
    # Step 2: Run tests
    run_tests
    
    # Step 3: Check errors
    check_errors
    
    # Step 4: Update components
    update_components
    
    # Step 5: Generate report
    generate_report
    
    echo "⏰ Next check in 2 hours..."
    echo "Press Ctrl+C to stop"
    echo ""
    
    # Wait 2 hours (7200 seconds)
    sleep 7200
done
