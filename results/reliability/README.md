# Reliability experiments

Run the following from the repository root with the project virtual environment active:

```powershell
python -m experiments.reliability --backend aer --repeats 20
python -m experiments.reliability --backend fake_fez --repeats 5
python -m experiments.reliability --sweep --repeats 10
python -m experiments.adaptive_sampling
python -m experiments.ml_stress
python run_ibm.py --backend aer --protocol bb84 --adaptive --n 4096 --eve 0 0.5 1
python run_chat.py --hybrid
```

**Baseline and sweep.** Each raw CSV row is one independently seeded protocol simulation. An interception probability of zero means no Eve. On Fake Fez, zero added readout noise still includes the backend's calibrated noise. E91 allocates attacked shots across four Eve settings. Count tables distinguish statistical rejection from uncertainty; both block an operational session. Five repeats per Fake Fez condition give coarse feasibility evidence. The archived baseline was measured before the E91 sign audit; rerunning uses the revised detector. The method column identifies the version. The sweep uses the revised bound.

**Adaptive BB84.** Each of the 180 scenarios/replicates feeds three policies the same random ordering of sifted bits. All share a two-sided error budget of 0.01. One-look runs spend it at 512 or 1,024 check bits. Adaptive runs split it over both tails and three predetermined looks (256, 512 and 1,024). Sampling stops at the first conclusive verdict. Compared with fixed 512, adaptive reduces inconclusive results from 105 to 70 while spending 289 more bits on average. Fixed 1,024 gives 66 inconclusives. These figures describe this scenario mixture; operational abort rate includes inconclusives.

**ML stress test.** Training uses only the original training split and the same five public measurements. The test uses three new disturbance levels and independent seeds, with additional 4% readout noise on selected attack runs. The frozen leaf-majority rule resolves 72 of 192 (37.5% coverage), all correctly. Forced-choice accuracy on the underlying scenario label is 116/192; mixed rows retain the underlying attack label and a separate readout field. Single-cause identification remains unreliable for symmetric disturbance.

**Hybrid demo.** Alice and Bob run in separate processes with an independently provisioned classical authentication secret. They authenticate the ephemeral ML-KEM-768 public key and ciphertext with role- and session-bound HMACs, derive traffic and confirmation keys from the fixed-length KEM and processed BB84 secrets using HKDF-SHA256, and confirm the transcript before messaging. The simulator parent supplies the BB84 component. KEM private material and hybrid traffic keys are derived inside the endpoint processes. The local machine and its controller are trusted. The demo uses the installed cryptography library's ML-KEM implementation. The concatenation/extraction pattern is informed by NIST SP 800-56C Rev. 2 section 2; that publication specifies different primary schemes and does not validate this experimental protocol. The BB84 entropy budget remains model-based. The Wi-Fi group room uses its existing key flow.

**Final validation.** Run Aer, Fake Fez and the available physical device with identical settings (for example 1,024 BB84 rounds, 384 check bits, 1,000 E91 shots per setting, alpha 0.01, Eve 0 and 1). Record calibration/run date, counts, bounds and job IDs. Submit real jobs only with a working account and the explicit hardware flag. Record the physical laptop trial separately, including blocked sending after abort and successful delivery after fresh key confirmation.

### Completing the two external trials

Matched simulator runs on 6 December 2026 used seed 1234, alpha 0.01, 1,024 BB84 transmissions with 384 check bits, and 1,000 E91 shots per setting. Measurements below are the rounded CLI values. E91 shows the lower confidence bound for |S|. The project test suite passed 68 tests with five legacy SamplerV2 warnings.

| Backend | Interception | BB84 QBER [bounds] | E91 S (lower bound) | BB84 / E91 decision |
|---|---:|---|---|---|
| Aer | 0% | 0.0000 [0.000, 0.077] | 2.946 (2.483) | Secure / Secure |
| Aer | 100% | 0.2344 [0.157, 0.312] | 1.480 (1.017) | Abort / Abort |
| Fake Fez | 0% | 0.0000 [0.000, 0.077] | 2.802 (2.339) | Secure / Secure |
| Fake Fez | 100% | 0.2943 [0.217, 0.372] | 1.280 (0.817) | Abort / Abort |

In the larger 30-session Fake Fez baseline (five repeats per protocol and interception level), both protocols accepted 5/5 clean runs, found 5/5 half-intercepted runs inconclusive and rejected 5/5 fully intercepted runs. Re-evaluating the stored E91 measurements with the revised two-sided bound changed zero verdicts across the Aer and Fake Fez baselines.

On 6 December 2026, the IBM Runtime instance lookup returned `No matching instances found`. The earlier IBM Fez job IDs in the main hardware report belong to the earlier validation. After confirming the correct IBM account has an active accessible instance, use PowerShell from the project root:

```powershell
.\venv\Scripts\python.exe -c "from qiskit_ibm_runtime import QiskitRuntimeService as S; print([b.name for b in S(instance='auto').backends(simulator=False, operational=True)])"
# Set this to an available device. For direct comparison with Fake Fez, use ibm_fez if listed.
$device = Read-Host 'IBM backend'
$runStamp = Get-Date -Format yyyyMMdd-HHmmss
.\venv\Scripts\python.exe -u run_ibm.py --backend $device --hardware --eve 0 1 --n 1024 --check-bits 384 --shots 1000 --alpha 0.01 --seed 1234 | Tee-Object -FilePath "results/reliability/qpu-$device-$runStamp.txt"
```

For the three-laptop trial, start `python run_dashboard.py --lan` on the host. Join from the host's Local address and from the private HTTPS invite on each of two other laptops. Keep all three messenger tabs active. Record the following observed outcomes and timestamps:

| Trial | Observation to capture |
|---|---|
| Clean BB84 exchange | Three named receivers acknowledge the key. A message from one guest decrypts at both other laptops. |
| Full interception | Record QBER and detector decision. All three clients block new messages. |
| Fresh clean exchange | Three fresh acknowledgements unlock sending. Verify a new message in the reverse direction. |
| Member leaves | Sending locks until a fresh exchange and acknowledgement by the remaining members. |

The LAN trial exercises the group room's simulated BB84 key. The separate `run_chat.py --hybrid` trial exercises two endpoint processes and ML-KEM-768.
