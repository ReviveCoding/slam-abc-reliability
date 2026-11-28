# SLAM A·B·C v9 실행 및 종합 분석

작성일: 2026년 11월 28일

## 1. 목적

v9의 목적은 v7과 v8에서 개발한 dual-mode estimator를 더 튜닝하는 것이 아니라, 다음 절차를 실제 실행 가능한 형태로 완성하고 사전 Go/No-go 규칙을 적용하는 것이었다.

1. Balanced, Conservative, Gain-oriented profile과 소스 해시를 다시 동결한다.
2. 기존 개발 기록을 재사용하지 않고 독립 RGB-D 기록 10개 이상을 확보한다.
3. 새 기록이 확보되면 4개 calibration, 6개 이상 blind split을 source-recording 수준에서 봉인한다.
4. Frozen Balanced를 pairwise와 trajectory에서 한 번만 평가한다.
5. Blind Accuracy Gate를 통과한 경우에만 local BA 정확도 실험으로 진행한다.
6. 실시간 배포 승격은 별도의 Pre-gate Efficiency Gate까지 통과한 경우에만 허용한다.
7. 신규 자료가 없어도 데이터 계약, frozen-model artifact, blind runner, local-BA one-shot correction 계약, 감사 절차를 구현한다.

## 2. 최종 판정

| 항목 | 결과 | 판정 |
|---|---:|---|
| 전체 테스트 | 101개 통과 | 구현 계약 통과 |
| v7 회귀 감사 | 40/40 통과 | 기존 결과 보존 |
| v8 독립 감사 | 43/43 통과 | 기존 결과 보존 |
| v9 독립 감사 | 47/47 통과 | 결과·계약 재집계 통과 |
| v8 결과 재계산 최대 차이 | 1.78e-15 | 수치적으로 동일 |
| 독립 기록 확보 시도 | 11개 후보 | 실제 시도 완료 |
| 확보된 적격 독립 기록 | 0개 | Blind test 불가 |
| v9 Pre-gate 계산 감소 | 24.80% | 50% 목표 실패 |
| v9 Pre-gate pair gain 유지 | 99.83% | 95% 목표 통과 |
| v9 Pre-gate translation 유지 | 99.17% | 95% 목표 통과 |
| v9 Pre-gate rotation 유지 | 99.18% | 95% 목표 통과 |
| Important-Full recall | 91.71% | 95% 목표 실패 |
| Full regret capture | 91.49% | 95% 목표 실패 |
| Blind Accuracy Gate | 평가 불가 | No-go |
| Local BA accuracy experiment | 미실행 | 사전 No-go 적용 |
| ORB-SLAM3/native integration | 미실행 | 사전 No-go 적용 |

v9의 최종 상태는 다음과 같다.

> Frozen dual-mode 방법의 재현성과 실행 계약은 강화됐지만, 독립 기록을 확보하지 못해 일반화 검증은 수행하지 못했다. Regret-weighted Pre-gate는 v8보다 성능 보존을 크게 높였으나 계산 절감과 중요한 Full 행동 recall 조건을 통과하지 못했다. 따라서 local BA와 native SLAM 확장은 수행하지 않았다.

이는 미완료가 아니라 사전에 정의한 중단 규칙을 적용한 결과다.

---

## 3. 정책 동결 및 회귀 검증

### 3.1 Frozen profile

| Profile | Translation | Rotation | Cosine | Full 진입 | Half 복귀 | EMA |
|---|---:|---:|---:|---:|---:|---:|
| Conservative | 10.3 mm | 0.218° | 0.0 | 3 | 2 | 0.8 |
| Balanced | 7.0 mm | 0.262° | 0.9 | 3 | 2 | 0.8 |
| Gain-oriented | 7.0 mm | 0.287° | 0.0 | 3 | 2 | 0.8 |

Frozen SHA-256:

- Conservative: `ff573538d38fdc47165b13a5e6676a5205c39577366f2153411655beb9208ddd`
- Balanced: `ab1de8c992a2748bc733fece89f6fb260873729ed1a7fe6b0ef614ca4b12368f`
- Gain-oriented: `b6192e401870538d2824d5052ce7915f18f49edfaf4d888e6725955675285095`

### 3.2 v8 기준선 재현

기존 여섯 기록, 세 label seed, 두 sampler seed의 총 216 run을 다시 계산했다. v8 저장 aggregate와 v9 재계산의 최대 절대 차이는 1.78e-15였다.

이는 다음을 확인한다.

1. v9 작업공간 생성 과정에서 v8 알고리즘과 결과가 바뀌지 않았다.
2. Profile threshold, temporal state machine, trajectory composition이 보존됐다.
3. 이후 No-go 결과가 기준선 손상 때문이 아니다.

---

## 4. 독립 RGB-D 자료 확보

### 4.1 실제 시도한 후보

다음 11개 후보에 대해 official TUM URL, webshare URL 또는 pinned Hugging Face mirror를 사용해 실제 다운로드를 요청했다.

1. Freiburg1 floor
2. Freiburg1 360
3. Freiburg1 room
4. Freiburg2 large-no-loop
5. Freiburg2 pioneer-slam
6. Freiburg3 long-office-household
7. Freiburg3 sitting-static
8. Freiburg3 walking-xyz
9. Freiburg3 sitting-rpy
10. Freiburg3 walking-static
11. Freiburg3 sitting-halfsphere

### 4.2 결과

모든 네트워크 경로에서 DNS resolution 실패 또는 timeout이 발생했다.

| 항목 | 값 |
|---|---:|
| 후보 | 11 |
| 다운로드 성공 | 0 |
| 구조 품질 검사 완료 | 0 |
| 적격 기록 | 0 |
| Calibration 기록 | 0 |
| Blind 기록 | 0 |

기존 desk2, room, plant, fr1_teddy, fr2_xyz, fr2_desk를 calibration 또는 blind로 바꾸지 않았다.

### 4.3 구현한 대체 경로

네트워크 가능한 환경에서 즉시 이어갈 수 있도록 다음 기능을 구현했다.

1. Official TUM, webshare, pinned mirror의 다중 URL fallback
2. DNS timeout이 전체 실행을 멈추지 않도록 별도 resolution timeout
3. Offline archive directory import
4. Archive SHA-256와 알려진 mirror hash 대조
5. Tar path traversal 방지
6. RGB-depth association 검사
7. Ground-truth coverage 검사
8. Timestamp monotonicity 검사
9. Missing image 검사
10. Duplicate RGB hash 검사
11. Source-recording split leakage 방지
12. Development-record 재사용 방지
13. Deterministic 4 calibration + 6 blind sealing

독립 archive를 `--offline-archive-dir`로 제공하면 동일 코드가 품질 검사와 split seal까지 수행한다.

---

## 5. Frozen correction model과 blind runner

v9 패키지에는 five-seed frozen correction models를 포함했다.

- Seed: 11, 23, 37, 53, 71
- Functional nominal: 기존 robust slope를 보존하고 intercept를 구조적으로 0으로 고정
- Legacy contrast와 legacy robust coefficient를 comparator로 함께 보존
- 각 파일의 SHA-256을 `results/v9_models/MODEL_MANIFEST.json`에 저장

새 raw sequence가 확보되면 다음 파이프라인을 실행할 수 있다.

1. `prepare_v9_sequence.py`로 fixed subset manifest 생성
2. ORB feature/depth cache 생성
3. 동일 physical correspondence에서 controlled injected bias 적용
4. No correction, Half, Full, legacy contrast, legacy robust, extra RANSAC 평가
5. Conservative, Balanced, Gain dual-mode 적용
6. Pairwise loss, harm, severe harm, estimator failure 기록
7. Segment-relative trajectory drift 기록
8. Balanced Accuracy Gate 자동 판정

Blind manifest가 없을 때 runner는 이전 개발자료를 대신 사용하지 않고 No-go receipt를 생성한다.

---

## 6. Regret-weighted Pre-gate v2

### 6.1 변경한 목표

v8 Pre-gate는 post-gate mode agreement를 주로 최적화했다. 그 결과 평균 agreement가 높아도 중요한 Full frame을 놓치면 trajectory 성능이 크게 떨어졌다.

v9에서는 Full frame의 중요도를 다음 두 신호로 구성했다.

1. 즉시 pair regret

\[
R_{pair}=\max\left(0,\frac{L_H-L_F}{\max(L_0,\epsilon)}\right)
\]

2. H=5 short-horizon teacher regret

Balanced teacher가 Full로 시작할 때, all-H sequence와 최적 teacher sequence의 objective 차이를 계산했다.

학습 sample weight는 target Full frame에만 중요도에 비례해 증가시켰다.

### 6.2 검증 구조

- Outer unit: held-out recording
- Inner unit: record-LORO
- Model: cost-sensitive logistic regression
- C grid: 0.05, 0.2, 1.0
- Regret multiplier: 0, 2, 5, 10
- Threshold: 0.1~0.9
- Sentinel: 0, 5, 10, 20
- Future loss, reference pose, future mode, remaining episode fraction: 입력 금지

### 6.3 결과

| 지표 | v9 결과 | Gate |
|---|---:|---:|
| Full 계산 감소 | 24.80% | 50% 이상 |
| Mode agreement | 98.83% | 보조 지표 |
| Important-Full recall | 91.71% | 95% 이상 |
| Regret capture | 91.49% | 95% 이상 |
| Pair gain 유지 | 99.83% | 95% 이상 |
| Translation 유지 | 99.17% | 95% 이상 |
| Rotation 유지 | 99.18% | 95% 이상 |
| Severe pair harm | 0 | 0 |
| Worst-record gain degradation | 0.21%p | 1%p 이하 |

### 6.4 기록별 결과

| 기록 | 계산 감소 | Important recall | Regret capture | Pair 유지 | Translation 유지 | Rotation 유지 |
|---|---:|---:|---:|---:|---:|---:|
| desk2 | 48.36% | 79.14% | 78.97% | 96.43% | 99.71% | 98.36% |
| room | 25.10% | 92.25% | 91.92% | 101.91% | 99.18% | 100.38% |
| plant | 29.71% | 91.48% | 91.71% | 100.83% | 97.38% | 97.55% |
| fr1_teddy | 45.61% | 87.38% | 86.32% | 99.78% | 98.78% | 98.81% |
| fr2_xyz | 0% | 100% | 100% | 100% | 100% | 100% |
| fr2_desk | 0% | 100% | 100% | 100% | 100% | 100% |

### 6.5 v8과의 비교

| 지표 | v8 nested Pre-gate | v9 regret-weighted |
|---|---:|---:|
| 계산 감소 | 45.66% | 24.80% |
| Pair 유지 | 91.44% | 99.83% |
| Translation 유지 | 94.89% | 99.17% |
| Rotation 유지 | 95.82% | 99.18% |

Regret weighting은 성능 fidelity를 크게 개선했지만 Full 계산을 훨씬 더 자주 허용했다. 결과적으로 다음 두 목표를 동시에 만족하지 못했다.

1. 계산을 절반 이상 줄인다.
2. 중요한 Full frame의 95% 이상을 보존한다.

즉, 현재 feature와 six-record data에서는 계산 효율과 rare-mode fidelity의 Pareto 한계가 남아 있다.

### 6.6 판정

Pre-gate v2는 No-go다.

긍정적 결과:

- Pair와 trajectory 성능을 거의 완전히 유지
- Severe harm 0
- Forbidden future features 없음
- Worst-record degradation 제한 통과

실패 결과:

- 계산 감소 50% 미달
- Important-Full recall 95% 미달
- Regret capture 95% 미달
- 모든 outer split에서 inner efficiency gate를 통과한 후보가 없음

Post-gate dual-mode는 정확도 연구용 기준으로 유지하고 Pre-gate는 연구 후보로 남긴다.

---

## 7. Accuracy Integration과 Deployment Gate 분리

v9는 local BA 정확도 연구와 실시간 배포 승격을 분리했다.

### 7.1 Accuracy readiness

필요 조건:

1. 독립 blind recording 6개 이상
2. Frozen Balanced Accuracy Gate 통과
3. Trajectory Gate 통과

결과:

- 독립 blind recording: 0
- Balanced blind: 평가 불가
- Trajectory blind: 평가 불가
- `local_ba_accuracy_go = false`

### 7.2 Deployment readiness

추가 필요 조건:

1. Local BA accuracy gate 통과
2. Pre-gate Efficiency Gate 통과

결과:

- Pre-gate: No-go
- `realtime_go = false`

### 7.3 수행하지 않은 작업

사전 No-go 규칙에 따라 다음 실험을 수행하지 않았다.

1. Local BA 성능 실험
2. Native ORB-SLAM3 tracking integration
3. Loop closure
4. IMU/VIO integration
5. 비동기 mapping queue

인터페이스 계약은 구현했다.

- N/H/F mode metadata
- One-shot corrected observation
- BA에서 corrected observation 재사용
- Double-correction 방지
- Accuracy readiness와 Deployment readiness 분리

---

## 8. 테스트와 감사

### 8.1 테스트

총 101개 테스트가 통과했다.

새 v9 테스트:

1. Frozen profile hash immutability
2. 유효 TUM fixture 품질 검사
3. Development recording의 blind 재사용 차단
4. Same-source corruption split leakage 차단
5. Accuracy Gate pass/fail
6. Local BA one-shot correction
7. Accuracy/Deployment readiness contract

### 8.2 독립 감사

v9 감사 47개가 모두 통과했다.

감사 범위:

- Policy hash
- Protocol hash
- Candidate acquisition 수
- Network failure 보존
- Development-record 재사용 없음
- v8 regression 수치
- Pre-gate 원시 CSV 재집계
- Pre-gate forbidden feature 없음
- Blind No-go receipt
- Native No-go receipt
- Frozen model hash
- Functional intercept zero
- v7 audit 40/40
- v8 audit 43/43
- Teacher replay 1,197 window mismatch 0

---

## 9. 현재 방어 가능한 주장

### 가능한 주장

> v9은 v8의 frozen dual-mode profile을 수치적으로 동일하게 재현하고, 독립 기록을 확보할 수 없는 환경에서 기존 개발 기록을 blind로 재사용하지 않았다.

> Regret-weighted nested record-LORO Pre-gate는 개발 기록에서 Balanced post-gate의 pair 및 trajectory 성능을 약 99% 유지했지만, Full 계산 감소와 important-Full recall의 사전 기준을 통과하지 못했다.

> v9은 독립 blind 성공과 Efficiency Gate 없이 local BA 또는 native SLAM 성능 실험을 실행하지 않는 분리된 Go/No-go 계약을 구현했다.

### 불가능한 주장

1. Balanced가 새 환경에 일반화한다.
2. Gain-oriented가 독립 기록에서 우수하다.
3. v9 Pre-gate가 배포 준비됐다.
4. Local BA 또는 ORB-SLAM3 성능이 개선됐다.
5. Natural feature localization bias가 보정됐다.
6. 선택적 안전성이 보장된다.

---

## 10. 다음 실행 진입점

v9 이후 threshold와 profile을 기존 여섯 기록에서 더 튜닝해서는 안 된다.

다음의 유일한 정당한 실행 순서는 다음과 같다.

1. 네트워크 가능한 환경에서 미사용 TUM archive를 다운로드한다.
2. `scripts/acquire_v9_data.py --offline-archive-dir <archive_dir>`를 실행한다.
3. 구조 품질 검사와 4/6 split seal을 확인한다.
4. 각 recording에 `prepare_v9_sequence.py --build-cache`를 실행한다.
5. `run_v9_blind_pairwise.py`를 실행한다.
6. Frozen Balanced Accuracy Gate를 판정한다.
7. 통과할 때만 post-gate 방식으로 local BA 정확도 pilot을 실행한다.
8. Pre-gate가 별도 Efficiency Gate를 통과할 때만 실시간 배포 후보로 승격한다.

## 11. 최종 결론

v9에서 알고리즘 성능 일반화는 검증되지 않았다. 그러나 다음 연구 단계에 필요한 실행 인프라는 완성됐다.

- Frozen profile과 hash
- 독립 데이터 acquisition 및 offline import
- Structural data quality gate
- Source-level split sealing
- Five-seed correction models
- Raw-recording blind pairwise/trajectory runner
- Regret-weighted Pre-gate v2
- Accuracy/Deployment readiness 분리
- Local BA one-shot factor contract
- 101개 테스트와 47개 독립 감사

가장 중요한 결론은 다음이다.

> 성능 fidelity를 보존하려면 현재 Pre-gate는 Full 계산을 너무 자주 수행해야 한다. 계산 절감을 우선하면 중요한 Full 결정을 놓친다. 이 Pareto 문제는 기존 여섯 기록을 더 튜닝해서 해결할 수 없으며, 독립 recording에서 frozen post-gate의 일반화를 먼저 확인한 뒤 새 자료로 Pre-gate를 재설계해야 한다.
