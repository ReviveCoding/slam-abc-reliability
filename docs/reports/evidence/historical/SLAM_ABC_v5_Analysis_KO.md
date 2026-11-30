# SLAM A·B·C v5 구현, 실험, 종합 분석

작성일: 2026-11-27, America/New_York

## 1. 목적과 결론

v5에서는 v3와 v4에서 확인된 병목을 대상으로 다음 세 실험을 수행했다.

1. **C**: 새로운 RANSAC을 반복 실행하지 않고 baseline branch를 보존하는 fixed-mask, hysteresis-mask, cached-hypothesis replay를 구현했다. 같은 계산량의 extra-RANSAC 비교도 포함했다.
2. **A**: C가 생성한 여러 최종 자세 후보 중 어떤 후보를 선택할지 기록 단위 leave-one-record-out 방식으로 학습했다.
3. **B**: 효과가 0인 checkpoint를 무작위로 늘리는 대신, 실패 전조, 기하 퇴화, 정책 불일치가 강한 상태를 능동적으로 수집하고 zero-inflated hurdle model과 graded support를 평가했다.

전체 계약 테스트 139개와 원시 결과 독립 재집계 1,356개가 통과했다.

### 최종 판정

| 방향 | 가장 중요한 결과 | 판정 |
| --- | --- | --- |
| C | Hysteresis half correction이 6개 기록 모두에서 평균 손실을 줄이고, 물리 pair 수준 severe harm 0, PnP-equivalent call 1을 기록 | v5의 가장 강한 후보. 다만 회고적 분석이며 pair harm 18.6%가 남음 |
| A | 학습 selector의 평균 정책은 특정 기록에서 큰 손상을 만들고, LCB는 손상을 줄였지만 worst-record 성능이 음수 | 고정 hysteresis 후보를 안정적으로 넘지 못함. 현재 selector는 채택하지 않음 |
| B | 능동 수집으로 84개 label 중 양수 9, 음수 12, failure-changing 5개를 확보. Hurdle+wait 정책은 LORO에서 3개 양수 개입, 음수·failure 증가 0 | 이전보다 학습 가능성이 높아졌으나, 독립 기록 수가 6개뿐이고 가장 큰 Teddy 이득을 놓침 |

v5의 가장 중요한 실질적 성과는 **C의 branch-preserving refinement**다. Full corrected RANSAC을 다시 실행하는 대신 baseline hypothesis와 inlier branch를 유지하거나 제한적으로 갱신하면, 평균 정확도와 기록 간 안정성의 절충이 크게 좋아졌다.

단, v5는 **새 blind test가 아니다**. desk2, room, plant, fr1_teddy, fr2_xyz, fr2_desk는 모두 v3 또는 v4 분석에서 이미 관찰된 기록이다. 실행 환경에서 새 TUM 기록을 내려받으려 했지만 네트워크/DNS 접근이 되지 않아 새 데이터를 대체하거나 결과를 blind test로 표현하지 않았다. 이번 결과는 알고리즘 진단과 다음 동결 후보 선택을 위한 retrospective experiment다.

---

## 2. 실험 범위와 공통 계약

### 2.1 평가 기록

| 기록 | 역할 | 비고 |
| --- | --- | --- |
| desk2, room, plant | 과거 기록 | v2-v4에서 이미 관찰 |
| fr1_teddy, fr2_xyz, fr2_desk | prospective replay | v3-v4에서 이미 관찰, v5에서는 blind 아님 |

C의 평가에는 physical pair, 3개 label seed, 2개 sampler schedule이 포함된다. 반복행은 동일한 물리 pair의 조건 반복이며, 독립 환경 수로 세지 않는다.

### 2.2 공통 자세 손실

유효 reference가 있는 경우 pose loss는 기존 프로젝트 계약을 유지한다.

\[
L
=
\lVert p-p_{ref}\rVert_2^2
+0.1\,\theta(R,R_{ref})^2.
\]

Estimator failure가 발생하고 reference가 유효하면 loss 1을 부여한다. Reference 결측과 estimator failure는 구분한다.

### 2.3 주요 결과 단위

C는 두 수준으로 집계했다.

1. **반복행 수준**: label seed와 sampler schedule을 포함한 모든 평가행.
2. **물리 pair 수준**: 같은 physical pair의 반복행 loss를 평균한 뒤 기록별 결과를 계산.

A의 selector와 C의 최종 후보 판단에는 물리 pair 수준 결과를 우선 사용했다. 같은 pair의 반복을 독립 성공 사례로 부풀리지 않기 위해서다.

### 2.4 재현과 검증

- 활성 테스트: **139개 통과**
- 독립 재집계: **1,356개 통과, 실패 0**
- v5 source hash 저장
- 기존 v3 결과는 수정하지 않음
- v5 코드와 결과는 별도 경로에 저장

---

# 3. C: Branch-preserving measurement correction

## 3.1 문제 정의

v3와 v4에서 pixel correction은 평균 pose loss를 줄였지만, hard RANSAC의 hypothesis와 inlier mask를 바꾸면서 일부 pair에서 큰 손상을 만들었다.

v5는 correction field 자체보다 **branch를 어떻게 유지할 것인가**에 집중했다.

비교한 핵심 방법은 다음과 같다.

| 방법 | 설명 | PnP-equivalent call |
| --- | --- | ---: |
| No correction | 편향이 주입된 관측을 그대로 PnP | 1 |
| Primary corrected RANSAC | 보정 후 전체 RANSAC 재실행 | 2 |
| Legacy contrast/robust | 기존 correction 후 전체 RANSAC | 2 |
| Fixed-mask correction | Baseline inlier mask와 initializer를 유지하고 corrected LM만 실행 | 1 |
| Hysteresis correction | 기존 inlier 유지에는 느슨한 기준, 새 inlier 진입에는 엄격한 기준 사용 | 1 |
| Cached-hypothesis replay | Baseline이 만든 hypothesis를 corrected observation에서 재점수화 | 1 |
| v4 post-gate | Full/half corrected PnP를 실행한 뒤 branch 상태로 선택 | 최대 3 |
| Extra RANSAC 144 | Baseline RANSAC hypothesis 수를 3배로 증가 | 3 |

## 3.2 Fixed-mask와 hysteresis refinement

### Fixed mask

Baseline이 선택한 inlier 집합 \(I_0\)과 pose \(T_0\)를 고정한다.

\[
T_{\alpha}
=
\arg\min_T
\sum_{i\in I_0}
\rho
\left(
\lVert \pi(TX_i)-u_i^{(\alpha)}\rVert^2
\right).
\]

새 RANSAC hypothesis는 생성하지 않는다.

### Hysteresis mask

Correction 후 residual을 \(r_i^{(\alpha)}\)라고 하면,

\[
I_\alpha
=
\{i\in I_0:r_i^{(\alpha)}\le \tau_{out}\}
\cup
\{i\notin I_0:r_i^{(\alpha)}\le \tau_{in}\},
\]

\[
\tau_{in}<\tau_{out}.
\]

v5에서 분석한 핵심 후보는

\[
\tau_{in}=3.0\text{ px},\qquad
\tau_{out}=4.0\text{ px},\qquad
\alpha=0.5
\]

이다.

이 후보는 개발 단계에서 최초로 선택된 full-strength 후보가 아니다. 모든 기록 결과를 분석한 뒤 확인한 **retrospective reliability candidate**다. 따라서 독립적으로 동결 검증된 최종 정책으로 표현하지 않는다.

## 3.3 개발 선택의 실패도 보존했다

rpy 개발 48 pair에서 자동 선택된 hysteresis 후보는 `hyst_i3_o4_a1`, 즉 full correction이었다.

그러나 실제 replay에서 이 후보는 desk2에서 6회, Teddy에서 1회의 estimator failure를 만들었다. Failure loss 1을 포함하면 desk2와 Teddy의 평균 결과가 크게 악화됐다.

이 음의 결과는 중요하다. 한 개발 slice의 평균 pose loss로 correction strength를 선택하면 다른 기록의 hard-estimator failure를 놓칠 수 있다.

## 3.4 물리 pair 수준 주요 결과

### 추천 retrospective candidate: `hyst_i3_o4_a0.5`

| 기록 | 무보정 대비 손실 감소 | Pair harm | Severe harm | 평균 진단 시간 | PnP-equivalent call |
| --- | ---: | ---: | ---: | ---: | ---: |
| desk2 | 6.434% | 26.42% | 0 | 36.19ms | 1 |
| fr1_teddy | 9.999% | 29.29% | 0 | 23.77ms | 1 |
| fr2_desk | 28.710% | 4.26% | 0 | 26.18ms | 1 |
| fr2_xyz | 44.782% | 0.42% | 0 | 28.42ms | 1 |
| plant | 6.535% | 28.87% | 0 | 26.08ms | 1 |
| room | 12.692% | 22.59% | 0 | 27.70ms | 1 |

기록 동일비중 요약:

- 평균 손실 감소: **18.19%**
- 중앙 기록 손실 감소: **11.35%**
- Worst-record 손실 감소: **6.43%**
- 기록 동일비중 pair harm: **18.64%**
- Pair-level severe harm: **0**
- 반복행 수준에서는 plant에서 severe row 1건(약 0.0697%)이 있었지만, 동일 physical pair의 label·sampler 반복을 평균한 pair 수준에서는 severe pair가 없었다.
- 평균 진단 시간: 약 **28.06ms**
- PnP-equivalent call: **1**

공유 호스트의 offline 시간이며 실제 실시간 latency 측정이 아니다.

## 3.5 다른 강한 비교군

| 방법 | 기록 동일비중 손실 감소 | Worst record | Pair harm | Pair severe | Calls |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fixed mask, full | 19.58% | 2.75% | 26.28% | 0 | 1 |
| Hysteresis, half | 18.19% | 6.43% | 18.64% | 0 | 1 |
| Primary corrected RANSAC | 19.13% | 0.72% | 26.81% | 0.50% | 2 |
| Legacy contrast RANSAC | 18.83% | 0.41% | 27.54% | 0.50% | 2 |
| Legacy robust RANSAC | 18.78% | 0.06% | 26.93% | 0.50% | 2 |
| v4 post-gate | 10.01% | 1.37% | 20.60% | 0 | 3 |
| Extra RANSAC 144 | 4.41% | -16.09% | 40.74% | 0.42% | 3 |

### 해석

- **Fixed-mask full**은 평균 이득이 가장 높지만 Teddy와 정밀 기록에서 harm이 크고 worst-record gain이 낮다.
- **Hysteresis half**는 평균 이득을 약간 포기하고 worst-record, harm, 계산량을 동시에 개선한다.
- **Primary/legacy corrected RANSAC**은 평균 이득은 비슷하지만 record worst-case와 severe harm이 더 나쁘다.
- **v4 post-gate**는 손상을 줄이지만 계산량 3배와 평균 이득 손실이 크다.
- **Extra RANSAC**은 desk2에서는 크게 좋아졌지만 Teddy에서 -16.09%로 악화했다. 단순히 계산량을 늘린 강한 baseline도 일관된 해법은 아니었다.

## 3.6 C의 성과와 한계

### 확인된 성과

1. Baseline branch를 유지하거나 제한적으로 수정하면 corrected RANSAC보다 기록 간 안정성이 좋아졌다.
2. Full correction보다 half correction이 평균과 tail의 절충에 유리했다.
3. Hysteresis half는 여섯 기록 모두에서 평균 손실을 줄였다.
4. Pair 수준 severe harm은 관찰되지 않았다.
5. Extra RANSAC보다 평균, worst-record, harm, 비용에서 유리했다.

### 남은 한계

1. 모든 기록은 이미 v3 또는 v4에서 관찰됐다.
2. 자연 pixel bias가 아니라 알려진 주입 bias와 통제 생성 label을 사용한다.
3. Pair harm 18.6%는 여전히 높다.
4. Half strength와 hysteresis threshold는 결과를 본 retrospective 분석으로 확인했다.
5. LM branch를 고정하는 방식은 baseline mask가 틀린 경우의 복구를 제한한다.
6. Native SLAM의 BA, loop closure, map update까지 검증하지 않았다.

### C 결론

현재 가장 강한 실험 결과는 다음과 같이 표현할 수 있다.

> 연구용 RGB-D PnP backend의 여섯 기존 기록에서, half-strength hysteresis branch-preserving correction은 무보정보다 모든 기록의 평균 pose loss를 줄였고, corrected RANSAC 및 compute-matched extra-RANSAC보다 안정적인 worst-record 성능과 낮은 tail harm을 보였다.

새 환경 일반화나 자연 bias 보정 성능으로 확대해서는 안 된다.

---

# 4. A: Candidate-specific endpoint selector

## 4.1 목적

A v5는 새로운 pose correction을 생성하지 않는다. C 실험에서 이미 생성한 여러 endpoint 중 어떤 것을 선택할지 학습한다.

후보는 다음을 포함한다.

- No correction
- Fixed mask, half/full
- Hysteresis, half/full
- Primary full/half RANSAC
- Legacy contrast/robust
- v4 post-gate
- Extra RANSAC 144

모든 후보는 같은 physical pair에서 비교된다.

## 4.2 특징과 모델

Pair별 후보 특징에는 다음이 포함된다.

- Candidate identity
- Correction strength
- Baseline/candidate inlier 수
- Inlier count difference와 ratio
- Inlier Jaccard overlap
- Same-hypothesis indicator
- PnP-equivalent calls
- 실행시간 진단

기록 단위 leave-one-record-out으로 다음 모델을 비교했다.

- Ridge, \(\lambda=1,10,100\)
- Small histogram gradient boosting

정책은 다음 세 가지다.

1. **Mean**: 예측 gain이 가장 큰 후보를 선택
2. **LCB**: 기록 holdout residual을 이용한 후보별 lower bound가 양수인 경우만 선택
3. **Harm gate**: 예측 harm probability가 낮은 경우만 선택

이 실험은 corrected PnP 결과를 이미 계산한 뒤 사용하는 post-estimator selector다. 저비용 online pre-gate가 아니다.

## 4.3 고정 후보 자체의 불안정성

훈련 기록에서 가장 좋은 고정 후보를 골라 held-out 기록에 적용했을 때 다음 결과가 나왔다.

- 5개 split에서는 `hyst_i3_o4_a0.5` 선택
- Teddy를 holdout한 split에서는 `extra_ransac_144` 선택
- Teddy에서 extra-RANSAC 결과: **-16.09%**

즉, 기록 평균으로 고정 후보를 고르는 절차도 작은 기록 수에서는 불안정하다.

## 4.4 학습 selector 결과

| 모델·정책 | 기록 동일비중 gain | Worst-record gain | 전체 harm | Action rate |
| --- | ---: | ---: | ---: | ---: |
| Ridge 10, mean | 15.00% | -15.57% | 25.65% | 99.93% |
| Ridge 10, LCB | 11.42% | -16.75% | 12.30% | 52.34% |
| Ridge 100, mean | 14.44% | -14.60% | 23.30% | 100% |
| Ridge 100, LCB | 10.43% | -16.36% | 11.93% | 48.55% |
| Ridge 100, harm gate | 0.63% | -0.24% | 0.68% | 7.50% |
| HGB, mean | 1.64% | -0.87% | 6.25% | 18.89% |
| HGB, harm gate | -0.03% | -0.17% | 0.14% | 0.51% |

### 해석

- Mean selector는 평균적으로는 좋아 보이지만 Teddy에서 큰 음의 성능을 냈다.
- LCB는 harm과 action rate를 줄였지만 worst-record는 여전히 크게 음수다.
- Harm gate는 거의 항상 abstain하며 전체 gain도 거의 0이다.
- HGB는 유익한 후보를 거의 선택하지 못했다.
- 학습 selector 중 어떤 것도 고정 hysteresis-half 후보의 worst-record와 harm 절충을 안정적으로 넘지 못했다.

## 4.5 A 결론

A v5의 candidate selector는 실패했다.

주요 원인은 다음과 같다.

1. 독립 기록이 6개뿐이다.
2. 후보별 gain 분포가 기록마다 크게 다르다.
3. Candidate output을 본 뒤 사용하는 post-estimator 특징도 Teddy 이동을 충분히 설명하지 못했다.
4. Calibration residual을 기록 단위로 구성하기에는 표본이 부족하다.
5. 안전 gate는 유익한 행동도 대부분 거절했다.

따라서 다음 단계에서는 학습 selector를 native SLAM에 연결하지 않는다. 현재는 `hyst_i3_o4_a0.5`를 retrospective engineering candidate로 유지하고, 새로운 기록에서 동결 검증하는 것이 먼저다.

---

# 5. B: Active paired-intervention learning

## 5.1 목적

기존 B label은 대부분 정확히 0이었고 failure-changing 사례가 거의 없었다. v5는 다음 상태를 우선 분기했다.

- Risk, age, aggressive 정책이 서로 다른 결정을 하는 상태
- Inlier fraction 급락
- Reprojection error 증가
- 기하 퇴화
- 실패 시작 또는 회복 근처
- 남은 keyframe budget이 적은 상태

각 selected checkpoint에서 동일 snapshot과 budget으로 다음 두 분기를 실행했다.

1. 현재 추가 keyframe 삽입 후 risk continuation
2. 현재 개입 없이 동일 risk continuation

## 5.2 수집 결과

| 기록 | 선택 checkpoint | 양수 효과 | 음수 효과 | Failure-changing |
| --- | ---: | ---: | ---: | ---: |
| desk2 | 24 | 2 | 1 | 1 |
| room | 12 | 1 | 3 | 4 |
| plant | 12 | 1 | 0 | 0 |
| fr1_teddy | 12 | 3 | 6 | 0 |
| fr2_desk, 앞 120프레임 | 12 | 2 | 2 | 0 |
| fr2_xyz, 앞 120프레임 | 12 | 0 | 0 | 0 |
| 합계 | **84** | **9** | **12** | **5** |

fr2_xyz와 fr2_desk는 240프레임 전체 baseline replay가 실행 한도를 넘겨 앞 120프레임으로 제한했다. 다른 기록과 동일한 전체 구간 비교가 아니므로 결과 해석에서 구분한다.

## 5.3 비교 모델

### Direct ridge

전체 effect를 하나의 ridge regression으로 예측한다.

### Hurdle model

효과가 0이 아닌지, 부호가 양수인지, 비영 효과의 크기가 얼마인지를 분리한다.

\[
\widehat V(x)
=
P(|\Delta U|>\epsilon\mid x)
\left(2P(\Delta U>0\mid |\Delta U|>\epsilon,x)-1\right)
E[|\Delta U|\mid |\Delta U|>\epsilon,x].
\]

### Graded support

훈련자료와의 표준화 거리 \(d(x)\)에 따라 예측을 축소한다.

\[
\widehat V_{\gamma}(x)
=
\exp(-\gamma d(x)^2)\widehat V(x).
\]

## 5.4 기록 단위 LORO 결과

### Direct ridge

- 6개 held-out 기록 모두에서 행동
- Desk2 +0.100초
- Teddy +1.899초
- Plant +0.500초
- Room에서는 qualified time 변화가 거의 0인데 failure time +2.001초
- Fr2 기록의 실제 이득 0 또는 missed opportunity

Direct model은 큰 Teddy 이득을 찾았지만 failure 증가 상태도 선택했다.

### Hurdle, \(\gamma=0\), gain+wait 조건

선택한 기록:

| 기록 | Checkpoint | 실제 \(\Delta U\) | Wait 대비 차이 | Failure 증가 |
| --- | ---: | ---: | ---: | ---: |
| desk2 | 6 | +0.100초 | 0.000초 | 0 |
| plant | 8 | +0.500초 | +0.500초 | 0 |
| room | 5 | +0.700초 | +0.900초 | 0 |

요약:

- 행동 기록: 3/6
- 양수 행동: 3
- 음수 행동: 0
- Failure 증가: 0
- 기록 평균 \(\Delta U\): **+0.2167초**

그러나 Teddy의 가장 큰 +1.899초 기회를 놓쳤고, fr2_desk의 +0.100초 기회도 놓쳤다.

### Failure probability gate

Failure-changing label은 5개뿐이었다. Failure probability 0.2 이하 조건을 추가하자 plant와 room의 실제 양수 행동까지 거절했고, 의미 있는 성능을 얻지 못했다.

현재 failure model은 유효한 risk estimator라기보다 자료 부족으로 과도하게 보수적인 분류기다.

## 5.5 B 결론

v5 active collection은 이전보다 분명히 나아졌다.

- 비영 효과 21개
- 양수 9개
- 음수 12개
- Failure-changing 5개

이는 B의 데이터셋 설계가 효과가 있음을 보여준다.

그러나 아직 정책 성능을 주장하기에는 부족하다.

1. 독립 기록이 6개뿐이다.
2. 기록 선택과 checkpoint 선택이 retrospective하다.
3. Teddy의 가장 큰 이득을 hurdle model이 놓쳤다.
4. Failure classifier의 양성 label이 5개뿐이다.
5. Fr2 두 기록은 120프레임으로 제한됐다.
6. 실제 비동기 map-update 비용은 포함하지 않았다.

현재 B의 주력 후보는 **hurdle model + now/wait 조건**이다. 배포 후보가 아니라 다음 label 수집 라운드의 active policy로 사용하는 것이 적절하다.

---

# 6. 세 방향의 종합 비교

| 항목 | C | A | B |
| --- | --- | --- | --- |
| 주된 성과 | Branch-preserving correction의 강한 평균·worst-record 개선 | Selector 실패 원인 규명 | 비영·failure label 수집 개선 |
| 가장 강한 후보 | Hysteresis half | 없음, 고정 C 후보가 더 강함 | Hurdle + wait |
| 일반화 증거 | 없음, 회고적 6기록 | 없음 | 없음 |
| Tail risk | Pair harm 18.6%, severe 0 | Selector에 따라 큰 worst-record 손상 | Failure label 부족 |
| 계산량 | 1 PnP-equivalent, post-gate보다 낮음 | 후보 계산 후 선택 비용 | Full-horizon branch 비용 큼 |
| 다음 단계 | 새 기록 동결 검증 | 새로운 기록 전까지 보류 | paired data 추가 수집 |

## 6.1 가장 강한 현재 후보

현재 성능, worst-record, pair harm, 계산량을 함께 보면 다음 후보가 가장 강하다.

> **Half-strength hysteresis branch-preserving correction**
>
> \(\tau_{in}=3.0\)px, \(\tau_{out}=4.0\)px, \(\alpha=0.5\)

다만 이 후보는 결과를 본 retrospective 분석으로 선택했다. 다음 단계에서는 파라미터를 고정하고 새로운 recording에서 평가해야 한다.

## 6.2 A와 B의 역할 재정의

- A는 당분간 C 후보를 자동 선택하는 모델이 아니라, 새 기록에서 candidate-specific gain distribution을 수집하는 audit layer로 두는 것이 좋다.
- B는 모델을 키우지 않고, hurdle policy를 사용해 다음에 branch할 checkpoint를 정하는 data-acquisition layer로 두는 것이 좋다.

---

# 7. 실패한 시도와 수정 기록

## 7.1 C baseline 계약 오류

첫 개발 실행에서 baseline을 편향이 주입된 무보정 관측이 아니라 깨끗한 원래 픽셀로 두는 오류를 발견했다. 이 실행 결과는 폐기했다. 기존 v3/v4 결과에는 영향이 없다.

수정 후 모든 비교는 동일한 주입 관측의 no-correction baseline을 사용했다.

## 7.2 CSV schema 오류

방법별 진단 필드가 달라 최초 저장에서 CSV schema가 충돌했다. 모든 방법 필드의 합집합을 사용하도록 수정하고 전부 재실행했다.

## 7.3 Threshold sigmoid overflow

Threshold-crossing soft score 계산의 overflow 경고를 안정적인 clipped sigmoid로 수정했다.

## 7.4 A random forest 메모리 누적

여러 LORO fit을 한 프로세스에서 반복할 때 메모리 회수가 지연됐다. Random forest 비교는 핵심 가설에 필수적이지 않아 제외하고, ridge와 작은 histogram gradient boosting만 유지했다.

## 7.5 B Freiburg2 실행 제한

fr2_xyz와 fr2_desk의 전체 240프레임 risk replay가 실행 한도를 넘었다. Label 다양성 진단으로 범위를 축소하고 앞 120프레임을 사용했다. 이 기록들을 full-horizon 정책 평가로 표현하지 않는다.

---

# 8. 통계적 한계

1. **Blind test가 아니다.** 여섯 기록 모두 이전 분석에 등장했다.
2. **독립 환경 수는 6개다.** Pair, label seed, sampler 반복을 환경 수로 세지 않는다.
3. **Reference-relative 평가다.** TUM reference에 대한 검증된 점별 true-pose bound는 없다.
4. **C는 주입 bias 실험이다.** 자연 feature bias의 학습·보정 결과가 아니다.
5. **C의 retrospective candidate 선택이 포함된다.** Hysteresis half는 새로운 blind 기록에서 재검증해야 한다.
6. **A LORO는 기록 수가 작다.** Selection-conditional calibration을 주장할 자료가 부족하다.
7. **B label 수가 작다.** 특히 failure-changing label 5개로 위험 확률을 추정할 수 없다.
8. **Offline 시간이다.** 공유 호스트의 함수 시간은 native SLAM latency가 아니다.

---

# 9. 다음 Go/No-go 기준

## C를 다음 native SLAM 단계로 진행

새 기록에서 다음이 모두 필요하다.

1. No correction 대비 모든 기록 평균 비악화
2. Legacy contrast 대비 기록 동일비중 평균 우위
3. Worst-record gain 양수
4. Pair harm이 v5 retrospective 후보보다 감소
5. Same-compute extra RANSAC 대비 우위
6. Natural or independently measured bias condition 추가

## A selector 재시도

다음 자료가 확보될 때만 재시도한다.

1. 독립 recording 수준 후보 gain calibration
2. Candidate-specific residual distribution
3. Selection score bin별 충분한 행동 사례
4. 고정 C 후보보다 worst-record 또는 harm의 추가 개선 가능성

## B 정책 학습 확대

다음 조건 전에 LSTM이나 Transformer로 확대하지 않는다.

1. 여러 독립 기록에서 양수·음수 effect 각각 수십 건
2. Failure 증가·감소 사례 각각 충분히 확보
3. Now와 wait의 우열이 바뀌는 사례 확보
4. Record LORO에서 유익 행동 recall이 0을 벗어남
5. Action-count-matched heuristic 대비 whole-route 개선

---

# 10. 최종 연구 판단

v5에서 성능적으로 가장 의미 있는 결과는 C다.

Branch-preserving correction은 기존 corrected RANSAC과 비슷한 평균 이득을 유지하면서, 계산량, worst-record 성능, severe harm을 개선했다. 특히 hysteresis half correction은 여섯 기록 모두에서 평균 손실을 줄였다.

A는 후보 선택 모델을 학습했지만 기록 간 shift를 해결하지 못했다. B는 효과가 있는 label을 더 잘 수집했으나 정책 일반화에는 아직 부족하다.

따라서 현재 연구 방향은 다음처럼 정리하는 것이 가장 근거가 강하다.

> Hard robust-estimator branch를 불필요하게 바꾸지 않도록 관측 보정을 제한하면, 단순한 corrected RANSAC이나 계산량을 늘린 RANSAC보다 더 안정적인 pose 개선을 얻을 수 있다. 다만 이 결론은 기존에 관찰한 RGB-D 기록과 주입 bias 조건의 retrospective 실험에 한정되며, 새 독립 기록과 native SLAM에서 검증해야 한다.

