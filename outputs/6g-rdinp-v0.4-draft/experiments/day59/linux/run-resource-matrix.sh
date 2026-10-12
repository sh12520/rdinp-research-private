#!/usr/bin/env bash
set -euo pipefail

if [[ ${EUID} -ne 0 || $# -ne 1 ]]; then
  echo "usage as root: $0 output_directory" >&2
  exit 2
fi
SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
OUTPUT_DIR=$1
mkdir -p -- "${OUTPUT_DIR}"
OUTPUT_DIR=$(cd -- "${OUTPUT_DIR}" && pwd)
if find "${OUTPUT_DIR}" -mindepth 1 -maxdepth 1 -print -quit | grep -q .; then
  echo "refusing to run: output directory is not empty" >&2
  exit 6
fi
for namespace in rdinp59-c rdinp59-r rdinp59-s; do
  ip netns list | awk '{print $1}' | grep -Fxq "${namespace}" || { echo "missing namespace: ${namespace}" >&2; exit 3; }
done

printf 'trialId\tscenario\treplicate\tclientPort\texpectedPcapPacketCount\texpectedOutcome\texpectedReason\n' >"${OUTPUT_DIR}/matrix-plan.tsv"
INDEX=0
TOTAL_EXPECTED_PCAP=0
for SCENARIO in STABLE_FEASIBLE STABLE_INFEASIBLE EPOCH_BEFORE_RESERVE EPOCH_AFTER_RESERVE; do
  for REPLICATE in 1 2 3; do
    CLIENT_PORT=$((49500 + INDEX))
    TRIAL_ID="D59-RS-${SCENARIO}-R${REPLICATE}"
    case "${SCENARIO}" in
      STABLE_FEASIBLE|EPOCH_AFTER_RESERVE)
        EXPECTED_PCAP=16; EXPECTED_OUTCOME=RESOURCE_COMMITTED; EXPECTED_REASON=COMMIT_APPLIED ;;
      STABLE_INFEASIBLE)
        EXPECTED_PCAP=8; EXPECTED_OUTCOME=RESOURCE_REJECTED; EXPECTED_REASON=INSUFFICIENT_RESOURCES ;;
      EPOCH_BEFORE_RESERVE)
        EXPECTED_PCAP=8; EXPECTED_OUTCOME=RESOURCE_REJECTED; EXPECTED_REASON=RESOURCE_EPOCH_CHANGED_INFEASIBLE ;;
    esac
    printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\n' \
      "${TRIAL_ID}" "${SCENARIO}" "${REPLICATE}" "${CLIENT_PORT}" "${EXPECTED_PCAP}" "${EXPECTED_OUTCOME}" "${EXPECTED_REASON}" \
      >>"${OUTPUT_DIR}/matrix-plan.tsv"
    bash "${SCRIPT_DIR}/run-one-trial.sh" "${OUTPUT_DIR}" "${TRIAL_ID}" "${SCENARIO}" "${REPLICATE}" "${CLIENT_PORT}" "${EXPECTED_PCAP}"
    TOTAL_EXPECTED_PCAP=$((TOTAL_EXPECTED_PCAP + EXPECTED_PCAP))
    INDEX=$((INDEX + 1))
  done
done
[[ ${INDEX} -eq 12 ]] || { echo "internal matrix size error: ${INDEX}" >&2; exit 7; }
[[ ${TOTAL_EXPECTED_PCAP} -eq 144 ]] || { echo "internal aggregate PCAP oracle error: ${TOTAL_EXPECTED_PCAP}" >&2; exit 7; }
echo "Day59 resource semantics matrix executed: ${INDEX} trials; expected PCAP records=${TOTAL_EXPECTED_PCAP}"
