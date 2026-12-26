#!/bin/bash
# pod.sh push | pull | run "command"   (address in pod.env)
cd "$(dirname "$0")/.."; source gpu/pod.env; S="ssh -i $HOME/.ssh/runpod_ed25519 -p $POD_PORT -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile=$PWD/gpu/.known_hosts -o ServerAliveInterval=15 -o LogLevel=ERROR"
case "$1" in
 push) rsync -az -e "$S" --exclude .venv --exclude __pycache__ --exclude .pytest_cache --exclude pod.env --exclude .known_hosts --exclude '*.dylib' --exclude '*.so' gpu mfcir_full_v060 root@$POD_HOST:/root/w/ ;;
 pull) mkdir -p results; rsync -az -e "$S" root@$POD_HOST:/root/w/results/ results/ ;;
 run) $S root@$POD_HOST "mkdir -p /root/w/gpu /root/w/results; cd /root/w/gpu; export PATH=\$PATH:/usr/local/cuda/bin; $2" ;;
esac
