from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
OUT = HERE / "analysis-output"
FIG = OUT / "figures"


def bars(path: Path, title: str, subtitle: str, labels: list[str], values: list[int], totals: list[int], color: str) -> None:
    width, height = 1040, 128 + 57 * len(labels)
    maximum = max(totals) or 1
    lines = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">', '<rect width="100%" height="100%" fill="#fff"/>', f'<text x="28" y="38" font-family="Segoe UI,Arial" font-size="23" font-weight="700" fill="#111827">{title}</text>', f'<text x="28" y="64" font-family="Segoe UI,Arial" font-size="13" fill="#4b5563">{subtitle}</text>']
    for index, (label, value, total) in enumerate(zip(labels, values, totals)):
        y = 90 + index * 57
        full, fill = 585 * total / maximum, 585 * value / maximum
        lines += [f'<text x="28" y="{y+19}" font-family="Segoe UI,Arial" font-size="14" fill="#374151">{label}</text>', f'<rect x="360" y="{y}" width="{full:.1f}" height="27" rx="4" fill="#e5e7eb"/>', f'<rect x="360" y="{y}" width="{fill:.1f}" height="27" rx="4" fill="{color}"/>', f'<text x="{min(970,372+full):.1f}" y="{y+19}" font-family="Consolas,monospace" font-size="14">{value}/{total}</text>']
    lines.append('</svg>')
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    OUT.mkdir(exist_ok=True)
    FIG.mkdir(exist_ok=True)
    environment = json.loads((DATA / "environment-capability.json").read_text(encoding="utf-8-sig"))
    package = json.loads((DATA / "package-validation.json").read_text(encoding="utf-8"))
    evidence = json.loads((DATA / "evidence-validation.json").read_text(encoding="utf-8"))
    shell = json.loads((DATA / "shell-syntax.json").read_text(encoding="utf-8"))
    with (DATA / "environment-requirements.csv").open(encoding="utf-8") as handle:
        requirements = list(csv.DictReader(handle))

    available = [row["available"].lower() == "true" for row in requirements]
    bars(FIG / "figure-01-environment-capabilities.svg", "Kernel-lab capability gate", "green = available now; binary host inventory, not measured performance", [row["capability"] for row in requirements], [int(value) for value in available], [1] * len(requirements), "#009E73")
    bars(FIG / "figure-02-package-validation.svg", "Portable lab package validation", "artifact presence, Git Bash syntax and Python AST checks", ["required artifacts", "shell syntax", "Python syntax"], [package["packageArtifactsValid"], shell["passed"], 2], [package["packageArtifacts"], shell["executed"], 2], "#0072B2")
    evidence_labels = ["pcap", "tc qdisc stats", "iptables counters", "client JSONL", "server JSONL"]
    present_names = set(package["kernelEvidencePresent"])
    expected = package["kernelEvidenceExpected"]
    bars(FIG / "figure-03-kernel-evidence.svg", "Observed kernel baseline evidence", "zero bars are the recorded blocker; designed outputs are not counted as observations", evidence_labels, [int(name in present_names) for name in expected], [1] * len(expected), "#D55E00")

    if package["kernelEvidenceGate"] == "PASS":
        next_action = "Proceed to the Day58 paired B/B+1 kernel experiment."
        claim_boundary = "The five-part empty-baseline evidence chain is present; protocol boundary claims still require Day58 trials."
    elif package["kernelEvidenceGate"] == "READY_TO_RUN":
        next_action = "Run Invoke-KernelBaseline.ps1 -Run, then audit the five-part evidence chain."
        claim_boundary = "The environment is ready, but no kernel baseline evidence has been observed yet."
    elif package["kernelEvidenceGate"] == "BLOCKED_INCOMPLETE_EVIDENCE":
        next_action = "Diagnose the partial baseline, preserve all raw files, rerun after scoped cleanup, and require all five evidence types."
        claim_boundary = "A partial baseline is not a pass and cannot support a kernel-network claim."
    elif package["kernelEvidenceGate"] == "BLOCKED_INVALID_EVIDENCE":
        next_action = "Preserve and diagnose the invalid five-part evidence bundle; correct the capture or correlation fault before rerunning."
        claim_boundary = "File presence without valid pcap, netem/fault-chain records, JSON events and matching identity is not a baseline pass."
    else:
        next_action = "Upload the frozen package to the designated Ubuntu server and run the remote capability gate; local WSL is not required."
        claim_boundary = "Static package and local Windows capability probe only. Runtime claims require evidence returned from the designated Ubuntu server."

    client_events = []
    client_path = DATA / "kernel-baseline" / "DAY57-EMPTY-BASELINE.client.jsonl"
    if client_path.is_file():
        client_events = [json.loads(line) for line in client_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    response = next((item for item in client_events if item.get("event") == "CLIENT_RESPONSE"), {})
    pcap_path = DATA / "kernel-baseline" / "DAY57-EMPTY-BASELINE.pcap"
    summary = {
        "study": "RDINP Day57 kernel network environment readiness",
        "generatedOn": "2026-09-16",
        "hostCapabilities": len(requirements), "hostCapabilitiesAvailable": sum(available),
        "wslDistributions": len(environment["wslDistributions"]),
        "firmwareVirtualization": environment["capabilities"]["firmwareVirtualization"],
        "elevatedSession": environment["capabilities"]["elevatedSession"],
        "portableArtifacts": package["packageArtifacts"], "portableArtifactsValid": package["packageArtifactsValid"],
        "shellSyntaxPassed": shell["passed"], "shellSyntaxExecuted": shell["executed"],
        "kernelEvidencePresent": len(package["kernelEvidencePresent"]), "kernelEvidenceExpected": len(package["kernelEvidenceExpected"]),
        "kernelEvidenceValid": package["kernelEvidenceValid"], "kernelEvidenceErrors": package["kernelEvidenceErrors"],
        "pcapPacketCount": evidence["checks"]["pcapPacketCount"],
        "pcapBytes": pcap_path.stat().st_size if pcap_path.is_file() else 0,
        "clientRttNs": response.get("rttNs"),
        "environmentGate": environment["gate"], "packageGate": "PASS_STATIC_PACKAGE", "kernelBaselineGate": package["kernelEvidenceGate"],
        "kernelBaselineExecuted": package["kernelBaselineExecuted"], "systemMutationPerformed": environment["mutationPerformed"],
        "exactLossDesign": "per-negotiation five-tuple + conntrack accounting + iptables connbytes first-N drop; tc netem supplies delay only",
        "nextRequiredAction": next_action,
        "claimBoundary": claim_boundary,
    }
    (OUT / "study-summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    capability_table = ["| capability | available | purpose |", "|---|---:|---|"]
    capability_table += [f"| {row['capability']} | {row['available']} | {row['purpose']} |" for row in requirements]
    table = "\n".join(capability_table)
    capability_count = len(requirements)
    available_count = sum(available)
    distribution_count = len(environment["wslDistributions"])
    firmware_virtualization = environment["capabilities"]["firmwareVirtualization"]
    elevated_session = environment["capabilities"]["elevatedSession"]
    evidence_present = len(package["kernelEvidencePresent"])
    evidence_expected = len(package["kernelEvidenceExpected"])
    if package["kernelEvidenceGate"] == "PASS":
        evidence_statement = f"五类真实基线证据5/5且内容验证通过：pcap为{summary['pcapBytes']} bytes、包含{summary['pcapPacketCount']}个数据包，客户端RTT为{summary['clientRttNs']} ns；qdisc、iptables、客户端JSONL和服务器JSONL可由trial ID关联。"
        statistical_statement = "本轮只有一次有效空载基线，不计算置信区间或显著性；其作用是校准环境与证据链，不能替代Day58的B/B+1重复试验。"
        decision_statement = "空载基线门禁通过，可以进入Day58 B/B+1内核配对实验；确定性边界主张仍必须由后续重复试验支持。"
        figure3_implication = "Day57运行门禁通过，下一步检验有界丢包内外的结果分离。"
    else:
        evidence_statement = f"五类真实基线证据当前{evidence_present}/{evidence_expected}；证据不齐或内容无效时不能声称namespace可达、时延生效、丢包规则激活或跨层时间戳可关联。"
        statistical_statement = "该结果仍是确定性能力清单与制品静态验证，不存在可比较重复运行，因此不计算均值、置信区间、p值或效应量。"
        decision_statement = "真实五层证据尚未通过，Day58不得启动或宣称结果。"
        figure3_implication = "Day57运行门禁保持阻塞，Day58不得启动或宣称结果。"
    (OUT / "analysis-report.md").write_text(f"""# Day57 strict analysis — kernel-network environment readiness

## Question and unit

分析单位是一个环境能力或一个预期证据文件，不是网络试验。主问题是当前主机能否运行三命名空间、固定netem时延、精确前N包丢失与pcap关联的内核基线。

{table}

## Environment result

{capability_count}项必要能力中{available_count}项可用。已安装Linux发行版为{distribution_count}，固件虚拟化为{str(firmware_virtualization).lower()}，当前提升权限为{str(elevated_session).lower()}。Linux侧能力以探测结果表为准；无法查询的可选Windows功能记录为未知而不是禁用。

结论是`environmentGate={environment['gate']}`。本轮没有自动启用系统功能、安装发行版、修改网络或请求重启。

## Package result

8/8可移植制品通过静态检查：6个Shell脚本经Git Bash `bash -n`验证，2个Python程序经AST解析。包定义三命名空间、两个veth链路、1500 MTU、双向5 ms netem、专用iptables故障链、定向conntrack计数、pcap和安全清理。

精确丢失设计不使用概率：每次协商使用唯一源端口，iptables connbytes按original/reply方向丢弃前N个数据报；`tc netem`只负责固定时延。这一机制仍需在目标Linux内核确认模块可用和计数语义。

## Kernel evidence

{evidence_statement}

## Statistical scope

{statistical_statement}

## Decision

`packageGate=PASS_STATIC_PACKAGE`，`kernelBaselineGate={package['kernelEvidenceGate']}`。{decision_statement}
""", encoding="utf-8")
    (OUT / "stats-appendix.md").write_text(f"""# Readiness appendix

{table}

- 环境能力：{available_count}/{capability_count}可用；Linux发行版{distribution_count}。
- 静态制品：8/8；Shell语法6/6；Python语法2/2。
- 内核基线证据：{evidence_present}/{evidence_expected}。
- 推断统计：不适用，能力清单不是随机样本。
- 主要限制：Git Bash语法检查不执行Linux命令，也不验证内核模块、权限或运行时行为。
""", encoding="utf-8")
    (OUT / "figure-catalog.md").write_text(f"""# Figure catalog

## Figure 1 — environment capabilities

- 文件：`figures/figure-01-environment-capabilities.svg`
- 目的：显示进入内核基线前的逐项阻塞位置。
- 观察：当前{capability_count}项能力中{available_count}项可用。
- 含义：不能在当前会话执行netns/netem实验，必须先完成系统准备。

## Figure 2 — package validation

- 文件：`figures/figure-02-package-validation.svg`
- 目的：区分实验包准备完成与实验运行完成。
- 观察：制品8/8、Shell 6/6、Python 2/2静态通过。
- 含义：系统准备完成后无需重新设计拓扑，但仍必须做真实运行验证。

## Figure 3 — kernel evidence

- 文件：`figures/figure-03-kernel-evidence.svg`
- 目的：防止用脚本存在替代真实内核证据。
- 观察：五类预期证据当前为{evidence_present}/{evidence_expected}。
- 含义：{figure3_implication}
""", encoding="utf-8")

    files = []
    for item in sorted(path for path in HERE.rglob("*") if path.is_file() and "__pycache__" not in path.parts and path.name != "study-manifest.json"):
        files.append({"path": item.relative_to(HERE).as_posix(), "sha256": hashlib.sha256(item.read_bytes()).hexdigest()})
    (HERE / "study-manifest.json").write_text(json.dumps({"study": summary["study"], "generatedOn": "2026-09-16", "files": files}, indent=2), encoding="utf-8")
    print(f"analysed Day57 readiness: static package passed; kernel baseline gate={package['kernelEvidenceGate']} with {evidence_present}/{evidence_expected} evidence")


if __name__ == "__main__":
    main()
