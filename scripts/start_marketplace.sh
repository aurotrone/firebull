#!/bin/bash
cd ~/workspace/bots/casama/src
setsid nohup .venv/bin/python scripts/marketplace.py > workspace/marketplace.log 2>&1 < /dev/null &
echo $! > workspace/marketplace.pid
