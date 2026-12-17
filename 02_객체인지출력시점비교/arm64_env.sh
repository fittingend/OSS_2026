# Shared by the stack launcher and the scenario image check.
export ARCH=aarch64
export INTEGRATED_IMAGE=decision-ap-integrated:local-aarch64
export DOCKER_DEFAULT_PLATFORM=linux/arm64
export NATIVE_DECISION_IMAGE="${NATIVE_DECISION_IMAGE:-junohb/autoware-partition:sample-adsw-decision-arm64}"
# Control already runs the Autoware system and diagnostic nodes.
export NATIVE_DECISION_LAUNCH_SYSTEM=false
