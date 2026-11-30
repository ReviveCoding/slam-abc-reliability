# SLAM A·B·C v6 개선 실험 종합 분석

작성일: 2026년 11월 27일, America/New_York

## 1. 목적과 최종 결론

v6에서는 v5 이후 제안한 개선 방향을 실제 코드와 재생 실험으로 검증했다.

1. **C**: 고정 hysteresis를 장면별 residual scale, soft hysteresis, 시간 smoothing, threshold-crossing strength, baseline-hypothesis replay로 확장했다.
2. **A**: 여러 C endpoint를 기록 단위 random-effect 또는 worst-record 기준으로 선택할 수 있는지 검증했다.
3. **B**: active checkpoint에 무작위 합법 checkpoint를 추가하고, hurdle effect, now-versus-wait ranking, graded support를 기록 단위로 다시 평가했다.
4. **Trajectory diagnostic**: pairwise pose 개선이 segment-relative 누적 궤적 오차로 이어지는지 추가 확인했다.

전체 계약·회귀 테스트는 **143개 통과**, 원시 결과 독립 재집계는 **180개 통과**, 실패는 0이다.

### 최종 판정

| 방향 | 핵심 결과 | 판정 |
| --- | --- | --- |
| C scale-adaptive | 6개 기록 평균 손실 감소 16.96%, worst-record +7.33%, pair harm 21.49% | 고정 hysteresis-half의 평균 18.19%, pair harm 18.64%를 넘지 못함 |
| C soft·temporal | rpy 개발에서 약 -3.2%~-3.5% 손실 증가, pair harm 56%~63% | 전체 기록 확장 중단 |
| C replay | rpy에서 낮은 harm으로 소폭 개선했으나, 기존 6기록 replay는 room -3.23%, 평균 +0.53% | 안정적 주력 후보 아님 |
| A calibration | 고정 hysteresis-half가 최고 평균 gain 18.19%; worst/LCB는 worst-record를 소폭 개선했으나 평균·harm 악화 | 학습 선택기 추가 가치 없음 |
| B label 확장 | 총 132 label, 양수 13, 음수 17, failure-changing 7 | 데이터 다양성은 개선 |
| B label-set LORO | direct model 기록 평균 +0.450초 | 선택된 checkpoint 집합 내부 결과 |
| B whole-route LORO | direct policy 기록 평균 +0.033초, Teddy -0.401초 | 실제 정책 일반화 실패 |
| C trajectory | branch-preserving half는 baseline보다 누적 drift 감소, 그러나 full corrected RANSAC보다 크게 낮음 | 신뢰성 절충은 있으나 장기 정확도 비용 확인 |

**v6에서 v5의 고정 half-strength hysteresis correction을 대체할 후보는 나오지 않았다.**

현재 가장 강한 성능 후보는 여전히 다음이다.

\[
\tau_{in}=3.0\text{ px},\qquad
\tau_{out}=4.0\text{ px},\qquad
\alpha=0.5.
\]

다만 v6 trajectory 진단에서는 full corrected RANSAC과 legacy contrast가 누적 drift를 훨씬 더 크게 줄였다. 따라서 다음 연구는 pairwise tail harm과 trajectory drift 사이의 절충을 직접 최적화해야 한다.

---

## 2. 범위와 해석 계약

### 2.1 사용 기록

- 개발: 기존 `fr1_rpy` 48개 사전 고정 pair
- 회고 평가: `desk2`, `room`, `plant`, `fr1_teddy`, `fr2_xyz`, `fr2_desk`
- B의 `fr2_xyz`, `fr2_desk` random branch는 기존 계약과 같이 앞 120프레임만 사용

모든 기록은 이전 v3-v5 분석에서 이미 관찰됐다. 따라서 v6는 blind test가 아니다.

### 2.2 Backend 범위

현재 backend는 ORB 특징, RGB-D 3D-2D 대응, 명시적 minimal PnP schedule, LM refinement와 keyframe anchoring을 사용한다.

포함하지 않는 것:

- Bundle adjustment
- Loop closure
- IMU
- 실제 비동기 mapping queue
- Native ORB-SLAM3 전체 시스템

### 2.3 독립 단위

- 같은 physical pair의 label seed와 sampler 반복은 독립 환경으로 세지 않는다.
- 환경 또는 recording 수준 독립 표본은 6개다.
- B의 checkpoint도 같은 기록 안에서 상관된 상태다.

### 2.4 손실

유효 reference가 있을 때 자세 손실은 기존 계약을 유지한다.

\[
L=\lVert p-p_{ref}\rVert_2^2+0.1\theta(R,R_{ref})^2.
\]

Estimator failure는 loss 1로 처리하며, reference 결측과 분리한다.

---

# 3. C: Scale-adaptive, soft, temporal, replay 실험

## 3.1 구현한 후보

### Scene-adaptive scale

Baseline inlier residual의 x-y component에서

\[
\widehat\sigma=1.4826\operatorname{MAD}(r_x,r_y)
\]

를 계산하고 0.65~1.50 사이로 제한했다.

Threshold는

\[
\tau_{in}=a_{in}\widehat\sigma,
\qquad
\tau_{out}=a_{out}\widehat\sigma
\]

로 설정했다.

비교한 multiplier:

- 2.5 / 3.5
- 3.0 / 4.0
- 3.5 / 4.5

Correction strength:

- 0.25
- 0.5
- 0.75
- 1.0 일부 후보

### Soft hysteresis

기존 inlier와 outlier에 서로 다른 sigmoid weight를 적용하고, weighted robust Gauss-Newton refinement를 구현했다.

### Temporal scale smoothing

\[
\sigma_t^{smooth}=0.8\sigma_{t-1}^{smooth}+0.2\sigma_t.
\]

### Threshold-crossing strength

0.25, 0.5, 0.75, 1.0 중 baseline threshold crossing 비율이 허용범위 이내인 가장 큰 strength를 선택했다.

### Baseline-hypothesis replay

Baseline이 생성한 top-8 또는 top-16 minimal hypothesis만 corrected pixels에서 다시 score했다. Baseline selected hypothesis가 유지되고 top-2 margin이 기준을 넘는 경우만 correction을 허용했다.

---

## 3.2 rpy 개발 전체 후보 결과

| 방법 | 손실 감소 | Pair harm | 행동률 | 판정 |
| --- | ---: | ---: | ---: | --- |
| Scale hard 3/4, α=0.75 | +0.426% | 52.08% | 100% | 평균은 양수지만 위험 큼 |
| Replay K16, margin .05 | +0.325% | 4.17% | 3.13% | 낮은 harm, 매우 낮은 효용 |
| Replay K16, margin .01 | +0.274% | 14.58% | 9.72% | 제한적 |
| Crossing gates | 0% | 0% | 0% | 전부 기권 |
| Soft hysteresis | -3.16%~-3.25% | 62.5% | 100% | 기각 |
| Temporal hard/soft | -3.16%~-3.45% | 60% 이상 | 100% | 기각 |
| Scale hard α=0.5 | -3.45% | 60.42% | 100% | 개발에서는 음수 |
| Fixed v5 hysteresis-half | -3.52% | 62.5% | 100% | 개발 기록에서는 음수 |

rpy 한 기록에서 α=0.75가 가장 높은 평균을 보였지만 pair의 절반 이상을 악화시켰다. Replay K16 margin .05는 harm이 낮았지만 실제 행동이 약 3%에 불과했다.

Soft refinement는 branch discontinuity를 줄이는 목적이었으나 해당 개발 slice에서는 hard hysteresis보다 나빴다. 구현한 weighted LM이 수치적으로 실패한 것이 아니라, soft로 포함한 관측들이 실제 자세 손실을 늘린 결과다.

---

## 3.3 Scale-adaptive half의 6개 기록 결과

| 기록 | 손실 감소 | Pair harm | Pair severe | Pose valid |
| --- | ---: | ---: | ---: | ---: |
| desk2 | 8.10% | 26.42% | 0 | 100% |
| fr1_teddy | 13.18% | 32.22% | 0.42% | 100% |
| fr2_desk | 25.06% | 11.70% | 0 | 100% |
| fr2_xyz | 35.72% | 3.77% | 0 | 100% |
| plant | 7.33% | 29.71% | 0 | 100% |
| room | 12.36% | 25.10% | 0 | 100% |

기록 동일비중 집계:

- 평균 손실 감소: **16.96%**
- 기록 중앙값: **12.77%**
- Worst-record: **+7.33%**
- Pair harm: **21.49%**
- Pair severe: 약 **0.07%**
- 평균 저장 진단시간: 약 **26.0ms**

### 고정 hysteresis-half와 비교

| 방법 | 평균 손실 감소 | Worst record | Pair harm | Pair severe |
| --- | ---: | ---: | ---: | ---: |
| 고정 hysteresis-half | 18.19% | +6.43% | 18.64% | 0 |
| Scale-adaptive half | 16.96% | +7.33% | 21.49% | 0.07% |

Scale-adaptive 방식은 worst-record를 약 0.90%p 개선했지만 평균 이득은 1.23%p 낮고 harm은 2.85%p 높았다. 따라서 고정 후보를 대체하지 않는다.

### α=0.75의 실패

Scale-adaptive α=0.75는 Teddy, fr2, plant, room에서는 양의 결과가 있었지만 desk2에서 -182.1% 손실 감소와 estimator failure를 만들었다. 개발에서의 작은 양의 평균을 근거로 strength를 늘리는 것은 위험했다.

---

## 3.4 Replay gate의 6개 기록 결과

기존 v5에서 동일한 K16, margin .05 replay 계약을 6개 기록에 실행한 결과:

- 기록 평균 손실 감소: **0.53%**
- Worst-record: **room -3.23%**
- 평균 row harm: 약 **6.50%**
- 행동률: 약 13%~25%
- 평균 진단시간: 약 63ms

Replay는 보정 빈도와 harm을 낮췄지만 room에서 평균 손실이 음수가 되었고, 고정 hysteresis-half보다 효용이 매우 작았다.

즉, baseline hypothesis 유지 자체는 위험 진단에 유용하지만, 현재 replay score와 margin만으로 최종 pose 이득을 구분하기에는 부족하다.

---

## 3.5 Pairwise와 누적 trajectory의 차이

각 relative pose를 contiguous reference-valid segment 안에서 순차 합성해 segment-relative trajectory drift를 계산했다. BA, loop closure, global alignment는 사용하지 않았다.

### 기록 동일비중 누적 drift 감소

| 방법 | Translation RMSE 감소 | Worst translation 감소 | Rotation RMSE 감소 | Worst rotation 감소 |
| --- | ---: | ---: | ---: | ---: |
| Primary corrected RANSAC | 73.40% | 54.97% | 78.92% | 48.19% |
| Legacy contrast | 73.49% | 54.02% | 75.60% | 43.24% |
| 고정 hysteresis-half | 38.04% | 23.64% | 45.00% | 32.99% |
| Scale-adaptive half | 35.76% | 24.90% | 43.89% | 34.25% |

### 해석

Branch-preserving half correction은 pairwise harm과 worst-record 안정성에서 유리했지만, correction 크기를 제한하고 baseline branch를 유지하기 때문에 누적 drift 제거 능력은 full corrected RANSAC보다 크게 낮았다.

이 결과는 다음 절충을 명확하게 보여준다.

- **Full corrected RANSAC**: 더 높은 누적 정확도, 높은 pair harm과 branch risk
- **Hysteresis half**: 더 안정적인 pairwise 결과, 낮은 누적 drift 개선

다음 연구는 pairwise loss만이 아니라 short-horizon trajectory drift를 strength 선택 목표에 포함해야 한다.

---

## 3.6 C 결론

v6의 새로운 C 후보 중 고정 hysteresis-half를 명확히 넘은 방법은 없다.

- Scale adaptation: worst-record 소폭 개선, 평균·harm 악화
- Soft hysteresis: 개발에서 음수
- Temporal smoothing: 개발에서 추가 이득 없음
- Crossing gate: 전부 기권
- Replay: 낮은 harm, 낮은 이득, room 음수

따라서 다음 동결 후보는 계속 `hyst_i3_o4_a0.5`다.

다만 trajectory 결과를 고려하면 장기적으로는 다음 2-mode 정책이 유망하다.

1. 평상시 branch-preserving half correction
2. 누적 drift 위험이 높고 branch confidence가 충분할 때 제한적으로 full corrected RANSAC

---

# 4. A: Candidate-specific record calibration

## 4.1 후보

- Fixed-mask half/full
- Hysteresis half
- Primary corrected RANSAC
- Legacy contrast/robust
- v4 post-gate
- Extra RANSAC
- Replay K16 margin .05
- Scale-adaptive half
- No correction

## 4.2 비교한 기록 단위 규칙

1. Train-record 평균 gain 최대
2. Train-record worst gain 최대
3. Random-effect lower confidence bound
4. Harm-constrained mean
5. Reliability utility
6. 고정 hysteresis-half

## 4.3 결과

| 규칙 | 기록 평균 gain | 중앙값 | Worst-record | 평균 pair harm | 평균 severe |
| --- | ---: | ---: | ---: | ---: | ---: |
| 고정 hysteresis-half | 18.19% | 11.35% | +6.43% | 18.64% | 0 |
| Reliability utility | 18.19% | 11.35% | +6.43% | 18.64% | 0 |
| Worst-record | 16.96% | 12.77% | +7.33% | 21.49% | 0.07% |
| Random-effect LCB | 16.96% | 12.77% | +7.33% | 21.49% | 0.07% |
| Mean | 14.38% | 6.02% | +0.72% | 25.93% | 0.21% |
| Harm-constrained | 0.56% | 1.18% | -3.23% | 14.27% | 0.07% |

### 해석

Worst/LCB 규칙은 모든 split에서 scale-adaptive half를 선택했다. Worst-record gain은 고정 후보보다 약 0.90%p 좋아졌지만 평균 gain과 harm은 나빠졌다.

Reliability utility는 모든 split에서 고정 hysteresis-half를 선택했다. 즉, 현재 6개 기록에서는 학습 selector가 고정 후보를 개선하지 못했다.

Harm-constrained 규칙은 replay를 선택해 harm을 줄였지만 room의 음의 성능과 매우 낮은 평균 이득 때문에 실용성이 없었다.

### A 결론

A를 online selector로 확장할 근거는 없다. 다음 새 recording을 확보할 때까지 다음 역할만 유지한다.

- 후보별 gain/harm audit
- 기록 이동 탐지
- 고정 후보와 worst-record 절충 분석

---

# 5. B: Active + random paired-intervention learning

## 5.1 자료 확장

v5 active label 84개에 기록당 8개의 deterministic random legal checkpoint를 추가했다.

| 기록 | Active | Random | 양수 U | 음수 U | Failure-changing |
| --- | ---: | ---: | ---: | ---: | ---: |
| desk2 | 24 | 8 | 2 | 1 | 2 |
| Teddy | 12 | 8 | 6 | 11 | 0 |
| fr2_desk | 12 | 8 | 2 | 2 | 0 |
| fr2_xyz | 12 | 8 | 0 | 0 | 0 |
| plant | 12 | 8 | 1 | 0 | 0 |
| room | 12 | 8 | 2 | 3 | 5 |
| 합계 | 84 | 48 | **13** | **17** | **7** |

Random sampling은 Teddy의 양·음 효과와 room·desk2의 failure-changing 사례를 추가했지만, plant와 Freiburg2 기록에는 여전히 zero-effect label이 많았다.

## 5.2 선택된 label 안의 LORO

선택된 active+random checkpoint 집합 안에서 direct ridge는 다음 결과를 보였다.

- 기록 평균 U: +0.450초
- 양수 행동: 4기록
- 음수 행동: 0
- Failure 증가: 0

Hurdle은 +0.417초로 비슷했지만 fr2 기회를 더 많이 거절했다.

이 결과만 보면 개선처럼 보였으나, checkpoint 선택 집합 자체가 active/random sampling에 의해 제한되어 있었다.

## 5.3 전체 합법 checkpoint의 whole-route 평가

Held-out 기록의 모든 risk-policy checkpoint에서 모델을 실제 적용하고, 선택한 첫 개입을 끝까지 replay했다.

| 정책 | 기록 평균 U | 양수 기록 | 음수 기록 | Failure 증가 |
| --- | ---: | ---: | ---: | ---: |
| Direct gain | +0.033초 | 2 | 1 | 0 |
| Direct + wait | -0.083초 | 0 | 1 | 0 |
| Hurdle gain | -0.083초 | 0 | 1 | 0 |
| Hurdle + wait | -0.083초 | 0 | 1 | 0 |
| Earliest legal | +0.417초 | 3 | 0 | 1 |
| Min inlier | +0.017초 | 1 | 0 | 0 |
| Max RMSE | -0.067초 | 1 | 1 | 0 |
| Max age | -0.167초 | 0 | 3 | 1 |

### 주요 실패 사례

Direct gain은 Teddy에서 frame 7을 선택해 -0.401초를 만들었다. 선택 label 집합 안에서는 Teddy frame 4의 +1.899초 기회를 찾았지만, 전체 checkpoint policy에서는 더 이른 false positive에 먼저 개입했다.

Wait ranking은 이 문제를 해결하지 못했다. 오히려 Teddy에서 -0.501초 행동을 선택하거나 유용한 plant 개입을 놓쳤다.

Failure classifier는 failure-changing label 7개로 학습되어 신뢰할 수 없었다.

## 5.4 B 결론

Random exploration은 dataset coverage를 개선했지만 B policy 성능을 확보하지 못했다.

현재 B의 병목은 다음이다.

1. 효과가 있는 checkpoint의 희소성
2. 같은 feature에서 기록별 효과가 달라지는 state aliasing
3. 전체 checkpoint에서 발생하는 early false positive
4. Failure-changing 자료 부족
5. Freiburg2 기록의 120프레임 제한

다음 단계는 모델 확대가 아니라 다음 자료 수집이다.

- 양수·음수 effect 각 수십 건
- Failure 증가·감소 각 수십 건
- 지금과 기다림 우열이 뒤집히는 사례
- 여러 독립 recording
- 실제 비동기 반영 시각과 비용

---

# 6. 세 방향의 종합 판정

| 항목 | C | A | B |
| --- | --- | --- | --- |
| 주된 성과 | Scale·soft·replay의 한계, trajectory trade-off 규명 | 고정 후보가 selector보다 강함을 확인 | Random exploration과 whole-route policy gap 규명 |
| 새 성능 후보 | 없음 | 없음 | 없음 |
| 유지할 후보 | 고정 hysteresis-half | Audit layer | Paired-data engine |
| 가장 큰 위험 | Pair harm과 누적 drift 절충 | Recording shift | Early false positive와 label sparsity |
| 다음 단계 | Short-horizon drift-aware 2-mode correction | 새 기록의 candidate audit | 독립 기록 paired-label 수집 |

---

# 7. 다음 설계

## 7.1 C: 2-mode correction

다음 후보를 비교한다.

1. Hysteresis half를 기본 사용
2. 누적 drift proxy가 높고 hypothesis margin이 충분한 경우에만 full corrected RANSAC
3. 그 외 baseline

Short-horizon objective:

\[
J_t=\sum_{h=1}^{H}w_h L(T_{t:t+h}).
\]

Pairwise loss와 trajectory drift를 함께 최적화해야 한다.

## 7.2 A: 기록이 늘어날 때까지 재학습 보류

최소 조건:

- 독립 recording 12개 이상
- 후보마다 positive·negative record effect
- 고정 hysteresis보다 개선할 관측된 여지
- 선택 subset에서 후보별 calibration 가능

## 7.3 B: 데이터 수집 정책

Branch budget 일부를 무작위 checkpoint에 계속 배분한다.

- Active precursor 70~80%
- Random legal checkpoint 20~30%

첫 정책은 one-deviation을 유지하고, full route false-positive를 주된 평가로 삼는다.

---

# 8. 통계적 한계

1. Blind test가 아니다.
2. 독립 기록은 6개다.
3. C는 주입 pixel bias와 통제 생성 label을 사용한다.
4. A와 C는 reference-relative다.
5. Trajectory는 segment-relative composition이며 BA·loop closure가 없다.
6. B Freiburg2 random 자료는 120프레임이다.
7. 저장 시간은 offline shared-host 진단시간이다.
8. Soft/temporal 후보는 rpy 개발에서 기각되어 6개 기록 전체 계산을 수행하지 않았다.
9. Replay의 6기록 비교는 동일 계약의 v5 동결 결과를 재사용했다.

---

# 9. 검증과 재현

- 전체 테스트: 143개 통과
- v6 독립 감사: 180개 통과, 실패 0
- 새 source SHA-256 9개 저장
- 기존 v3-v5 결과 수정 없음

주요 증거:

| 내용 | 파일 |
| --- | --- |
| C 전체 개발 후보 | `results/v6_c_development/` |
| C scale 6기록 | `results/v6_c_scale/` |
| C trajectory | `results/v6_c_trajectory/` |
| C 방법 비교 합성 | `results/v6_synthesis/` |
| A 기록 calibration | `results/v6_a/` |
| B random label·모델 | `results/v6_b/` |
| 감사 | `results/v6_audits/` |
| 실행 범위·중단 기록 | `notes/V6_EXECUTION_NOTES.md` |

---

# 10. 최종 연구 판단

v6는 새로운 최고 성능 모델을 만들지는 못했다. 대신 다음 세 가지를 명확하게 확인했다.

1. **C**: 장면별 residual scale과 soft weighting은 고정 hysteresis의 성능을 자동으로 개선하지 않는다. Pairwise 안정성과 누적 drift 사이의 절충이 다음 핵심 문제다.
2. **A**: 기록 수가 6개인 조건에서 random-effect·worst-record calibration은 고정 후보를 일관되게 넘지 못한다.
3. **B**: 선택된 checkpoint 집합에서 좋아 보이는 효과 모델도 전체 합법 상태에서 실행하면 early false positive로 성능이 붕괴할 수 있다.

따라서 현재 가장 근거가 강한 다음 주제는 다음이다.

> Branch-preserving half correction을 기본으로 사용하되, short-horizon drift 위험과 robust-estimator branch confidence가 함께 높은 경우에만 더 강한 correction을 허용하는 2-mode reliable pose estimator.

새 독립 기록과 native local BA가 확보되기 전에는 A selector와 B learned scheduler를 성능 모듈로 확대하지 않는 것이 타당하다.
