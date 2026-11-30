# SLAM A·B·C v4 표적 개선 실험 종합 분석

2026년 11월 27일, America/New_York 기준

## 1. 이번 단계의 목적과 결론

v3에서 확인된 병목을 기준으로, 모델 규모를 키우기보다 실제 의사결정 규칙을 바꾸는 표적 개선을 구현하고 재생 실험을 수행했다.

- A: 기존 pose correction에 선형화 residual-consistency gate를 추가했다.
- B: 기존 direct-value 정책에서 margin과 support gate를 완화한 one-deviation 정책을 평가하고, 과거 기록의 paired label을 추가한 재학습 가능성도 점검했다.
- C: 보정 전후 PnP의 선택 가설과 inlier 변화가 안정적인 경우에만 full 또는 half correction을 채택하는 post-PnP gate를 구현했다.

이번 v4는 v3 결과를 본 뒤 설계한 회고적 표적 실험이다. 따라서 새 blind test나 독립적인 일반화 확인으로 해석하지 않는다. 원시 행, 선택 규칙, 실패한 후보와 음의 결과를 모두 보존했다.

### 최종 판단

| 방향 | 표적 개선 결과 | 채택 판단 |
| --- | --- | --- |
| A | 과거 기록에서 관측 손상 0을 만족한 threshold는 새 기록에서 거의 모든 행동을 거절했고, Teddy의 3개 행동 중 1개가 악화 | 주력 방법으로 기각. residual 감소는 true-pose 이득의 충분조건이 아님 |
| B | Hard support를 제거하면 7개 기록 중 5개에서 개입했고 desk2와 Teddy에서 합계 +0.399초를 얻었으나, 회고적 결과이며 OOD safeguard를 제거함 | 가설 유지, 정책 채택 보류. 더 많은 독립 paired label과 graded support가 필요 |
| C | 동일 PnP 가설과 inlier 수 변화 ±1 조건을 이용한 계층 gate가 새 3개 기록 모두에서 평균 loss를 감소시키고 severe harm 0을 기록 | 가장 유망한 진단층. 다만 Teddy에서 행동 중 35.6%가 악화하고 계산량이 큼 |

이번 결과에서 가장 실질적인 개선은 C다. 그러나 C도 항상 correction을 적용한 v3 primary의 평균 이득 일부를 포기하여 손상 빈도를 낮춘 절충이며, 실제 배포 가능한 저비용 pre-gate는 아니다.

## 2. 구현과 검증 범위

### 새 구현

| 파일 | 역할 |
| --- | --- |
| `slam_reliability/a_v4.py` | 선형화 residual consistency score와 threshold gate |
| `slam_reliability/b_v4.py` | 기존 direct policy의 margin·support 완화와 최초 개입 검색 |
| `slam_reliability/c_v4.py` | PnP branch state와 primary·fallback·baseline 선택 gate |
| `experiments/run_v4_targeted.py` | A·B·C 표적 재생 실험 |
| `experiments/analyze_b_expanded.py` | 4개 기록 paired label의 leave-one-record-out 진단 |
| `experiments/audit_v4_targeted.py` | 저장 CSV에서 summary를 독립 재집계 |

### 검증 결과

- 전체 테스트: 140개 통과
- 표적 결과 독립 재집계: 154개 항목 통과
- A·B·C 저장 summary와 원시 CSV의 주요 지표 일치
- 새 코드 source hash 보존

이 숫자는 검사 항목 수다. 독립 환경 수나 모델 성능 사례 수가 아니다.

## 3. A: residual-consistency gate

### 3.1 개선 가설

기존 A의 pose correction `d`가 현재 grouped residual `z`를 실제로 줄이는 경우에만 적용하면, 실제 pose 손상을 줄일 수 있다는 가설을 시험했다.

선형화된 잔차 변화는 다음과 같이 계산했다.

\[
z_{\text{after}} = z - Jd.
\]

Consistency score는

\[
s = \frac{\lVert z\rVert^2-\lVert z-Jd\rVert^2}
{\max(\lVert z\rVert^2,\epsilon)}
\]

로 정의했다. 기존 v3 primary가 correction을 제안했고 `s > threshold`일 때만 행동한다.

Threshold 후보는 0, 0.005, 0.01, 0.02, 0.05, 0.1이다. 과거 desk2·room·plant에서 각 기록의 평균 gain이 음수가 아니고, 관측된 harmful row가 0인 후보 중 기록 동일비중 평균 gain이 가장 높은 값을 선택했다.

### 3.2 선택된 threshold

선택값은 0.1이다.

| 과거 기록 | 전체 행 | 행동 | 행동률 | 평균 loss 감소 | 행동 중 손상 |
| --- | ---: | ---: | ---: | ---: | ---: |
| desk2 | 639 | 0 | 0% | 0% | 해당 없음 |
| room | 717 | 0 | 0% | 0% | 해당 없음 |
| plant | 717 | 2 | 0.279% | 1.307% | 0/2 |

과거 기록에서 손상이 0이라는 결과는 행동이 두 번뿐이라는 사실과 함께 해석해야 한다. 안전성을 입증하는 충분한 사례 수가 아니다.

### 3.3 새 기록 재생 결과

| 새 기록 | 전체 행 | 행동 | 행동률 | 평균 loss 감소 | 행동 중 손상 |
| --- | ---: | ---: | ---: | ---: | ---: |
| fr1_teddy | 717 | 3 | 0.418% | 0.0397% | 1/3, 33.3% |
| fr2_xyz | 717 | 0 | 0% | 0% | 해당 없음 |
| fr2_desk | 717 | 0 | 0% | 0% | 해당 없음 |

### 3.4 분석

이 gate는 사용 가능성이 매우 낮았다. 새 기록 전체 2,151행에서 3행만 행동했고, 그중 1행은 실제 pose loss를 증가시켰다.

Residual을 줄였는데도 true-pose loss가 증가할 수 있는 이유는 다음과 같다.

1. 현재 지도·깊이·대응 오차가 residual 안에 섞여 있다.
2. 잘못된 pose 방향으로 움직여도 현재 선형화 residual은 줄 수 있다.
3. grouped residual은 전체 PnP·RANSAC의 branch 변화를 나타내지 못한다.
4. 이 gate는 reference-free consistency이지 true-pose consistency가 아니다.

따라서 `s > 0.1`을 안전 조건으로 사용할 수 없다. 이 실험은 A의 병목이 단순한 residual 감소 여부가 아니라 selection-conditional error calibration이라는 기존 결론을 강화한다.

### 3.5 A의 다음 방향

채택하지 않는 수정:

- threshold를 더 낮춰 행동률만 높이는 방법
- 현재 residual 감소를 안전 인증으로 표현하는 방법
- full Q의 반복 횟수 확대만으로 문제를 해결하는 방법

다음으로 검증할 가치가 있는 방향:

1. Selector score 구간별 독립 calibration
2. 후보 행동이 선택된 subset에서의 coverage·harm 직접 평가
3. 후보별 별도 error set
4. 새로운 촬영 기록에서 action rate, conditional harm, overall gain의 공동 평가

A v4 gate는 주력 알고리즘으로 채택하지 않는다.

## 4. B: support·margin 완화와 label 확장

### 4.1 비교 정책

동결된 v3 Huber direct model을 유지하고 결정 규칙만 변경했다.

| 정책 | Margin | Support limit | 의미 |
| --- | ---: | ---: | --- |
| `v3_conservative` | 0.1초 | 5 | 기존 동결 정책 |
| `support10_direct` | 0 | 10 | support 범위만 완화 |
| `relaxed_direct` | 0 | 제한 없음 | margin과 hard support 제거 |

각 기록에서 risk baseline이 방문한 checkpoint를 사용하고, 학습 정책이 처음 개입하려는 시점에 한 번만 분기했다. 개입 분기와 무개입 분기는 같은 이후 risk continuation을 사용한다.

### 4.2 7개 기록 결과

| 정책 | 개입 기록 | 총 qualified-time 변화 | 개선 기록 | 악화 기록 | failure-time 변화 |
| --- | ---: | ---: | ---: | ---: | ---: |
| v3_conservative | 0/7 | 0초 | 0 | 0 | 0초 |
| support10_direct | 5/7 | -0.00099초 | 0 | 1 | 0초 |
| relaxed_direct | 5/7 | +0.39917초 | 2 | 0 | 0초 |

`relaxed_direct`의 실제 비영 효과는 두 기록에서 나왔다.

| 기록 | 개입 frame | qualified-time 변화 |
| --- | ---: | ---: |
| desk2 | 6 | +0.09991초 |
| fr1_teddy | 57 | +0.29926초 |

rpy, room, plant에서는 개입했지만 효과가 0이었다. fr2_xyz와 fr2_desk에서는 행동하지 않았다.

`support10_direct`는 Teddy에서 더 늦은 frame 72에 개입하여 -0.00099초가 되었고, desk2의 유익한 frame 6을 놓쳤다.

### 4.3 해석

결과는 hard support gate가 일부 유용한 상태를 OOD로 거절했다는 가설을 지지한다. 특히 Teddy에서 기존 정책은 support를 통과한 행동이 없었지만, 제한을 제거한 정책은 +0.299초의 한 번 개입을 찾았다.

그러나 이 결과로 `relaxed_direct`를 배포 정책으로 채택할 수는 없다.

1. 모든 7개 기록은 이전 v3 분석에서 이미 관찰한 기록이다.
2. OOD safeguard를 제거했기 때문에 새로운 환경의 tail risk가 커질 수 있다.
3. 한 번의 개입만 평가했다.
4. v3 failure head는 학습자료에서 failure effect가 전부 0이어서 실제 risk gate가 기능하지 않는다.
5. 정책 feature와 branch 계산 비용은 남는다.

### 4.4 label 확장 재학습 진단

기존 xyz 50개, rpy 51개 label에 desk2 10개와 room 9개를 추가해 총 120개의 paired checkpoint를 만들었다. 24개 전체 feature와 사전 정의한 10개 compact feature를 각각 Huber model로 적합하고, penalty 10·100·1000을 record leave-one-out으로 비교했다.

실제 유익한 행동 label은 120개 중 7개였다.

| Feature | Penalty | Now RMSE | Direct RMSE | 예측 행동 | True positive | False positive |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| full 24 | 10 | 0.546 | 0.548 | 3 | 0 | 3 |
| full 24 | 100 | 0.539 | 0.548 | 1 | 0 | 1 |
| full 24 | 1000 | 0.538 | 0.548 | 0 | 0 | 0 |
| compact 10 | 10 | 0.542 | 0.547 | 0 | 0 | 0 |
| compact 10 | 100 | 0.539 | 0.548 | 0 | 0 | 0 |
| compact 10 | 1000 | 0.539 | 0.548 | 0 | 0 | 0 |

어떤 조합도 7개의 실제 유익한 행동을 한 번도 맞히지 못했다. 강한 정규화는 false positive를 없애지만 모든 유용한 행동도 놓쳤다.

### 4.5 B의 결론과 다음 방향

현재 B의 병목은 margin 하나가 아니다. 데이터의 희소성, record shift, feature-state aliasing이 함께 작용한다.

주력 정책으로 채택하지 않는 것:

- hard support를 단순 제거한 relaxed policy
- 120개 label로 학습한 확장 모델
- 더 큰 LSTM/Transformer

유지할 가설:

- hard cutoff 대신 거리 기반 graded support penalty
- failure-effect가 실제로 존재하는 기록을 포함한 label 수집
- positive·negative intervention이 모두 있는 여러 recording
- action-count-matched heuristic과 비교
- 최대 한 번의 learned deviation을 유지한 단계적 실험

B v4는 “support 때문에 놓친 유용한 개입이 존재했다”는 원인 진단에는 성공했지만, 학습 정책 개선에는 성공하지 못했다.

## 5. C: PnP branch-stability gate

### 5.1 개선 가설

v3에서 pixel-bias correction이 hard inlier selection을 바꾸면서 pose tail harm을 만들었다. 따라서 보정 PnP가 baseline과 비슷한 robust-estimator branch를 유지할 때만 correction을 채택하면 손상을 줄일 수 있다는 가설을 시험했다.

각 PnP 결과를 다음 상태로 표현했다.

- 선택된 hypothesis ID
- physical inlier-ID mask hash
- inlier count
- pose validity

후보 gate는 다음 조건의 조합이다.

- 같은 hypothesis
- 같은 exact mask
- inlier-count 변화 0, 1, 2 이하
- inlier count non-decrease
- primary correction 실패 시 half-strength fallback 사용 여부

### 5.2 선택 규칙

과거 desk2·room·plant에서 다음 조건을 만족하는 후보만 허용했다.

1. strength=1 평가의 전체 행 harm 비율 15% 이하
2. 행동률 10% 이상
3. 각 기록의 평균 loss difference가 0 이하
4. 기록 동일비중 평균 loss difference 최소화

선택된 gate는 `hier_same_hyp_diff_1`이다.

- Primary full correction이 baseline과 같은 hypothesis이고 inlier count 차이가 1 이하이면 primary 채택
- 그렇지 않으면 half-strength fallback이 같은 조건을 만족할 때 fallback 채택
- 둘 다 아니면 baseline 유지

Exact mask 일치는 요구하지 않는다. 같은 개수의 다른 inlier 집합도 통과할 수 있다는 한계가 있다.

### 5.3 과거 기록 선택 결과

| 기록 | 행동률 | 평균 loss 감소 | 전체 행 harm | 행동 중 harm |
| --- | ---: | ---: | ---: | ---: |
| desk2 | 47.03% | 0.110% | 15.65% | 33.28% |
| room | 40.17% | 3.167% | 12.48% | 31.08% |
| plant | 38.28% | 3.906% | 12.55% | 32.79% |

전체 과거 행 기준 harm 비율은 13.48%, 행동률은 41.63%였다. Record별 harm이 15%를 넘은 desk2도 있으므로, 선택 조건은 전체 행 harm 기준이었다는 점을 구분해야 한다.

### 5.4 새 기록 재생 결과

| 기록 | 행동률 | Primary | Fallback | 평균 loss 감소 | 전체 행 harm | 행동 중 harm | Severe harm |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| fr1_teddy | 35.43% | 15.76% | 19.67% | 1.081% | 12.62% | 35.63% | 0 |
| fr2_xyz | 46.86% | 22.04% | 24.83% | 23.815% | 1.81% | 3.87% | 0 |
| fr2_desk | 39.61% | 17.99% | 21.62% | 0.00196% | 2.16% | 5.46% | 0 |

Translation·rotation RMSE는 다음과 같다.

| 기록 | Translation RMSE | Rotation RMSE |
| --- | ---: | ---: |
| fr1_teddy | 27.35mm | 0.877° |
| fr2_xyz | 2.84mm | 0.412° |
| fr2_desk | 5.57mm | 0.493° |

### 5.5 분석

C gate는 세 새 기록 모두에서 평균 loss를 감소시켰고, `loss difference > 0.001`로 정의한 severe harm은 없었다. 특히 fr2_xyz에서 23.8%의 loss 감소와 1.81%의 전체 harm 비율을 보였다.

하지만 Teddy에서는 행동 중 35.6%가 악화했다. 같은 hypothesis와 유사한 inlier count는 true-pose improvement를 보장하지 않는다.

또한 이 gate는 correction PnP를 실행한 뒤 결과를 보고 결정한다. Primary와 fallback까지 검사하려면 baseline 외에 최대 두 번의 추가 PnP가 필요하다. 따라서 현재 방식은 계산을 줄이는 online gate가 아니라 post-estimator rejection layer다.

v3 primary를 항상 사용하는 방법과 비교하면, 이 gate는 평균 개선의 일부를 포기해 harm을 줄이는 방향이다. 안정성과 효율 사이의 절충으로 이해해야 한다.

### 5.6 C의 다음 방향

즉시 채택 가능한 용도:

- 연구용 진단층
- corrected-PnP의 tail-risk 분석
- 후보 강도 선택의 retrospective benchmark

배포 전 필요한 개선:

1. Exact mask overlap 또는 ID-weighted overlap을 사용하는 더 정밀한 branch distance
2. Hypothesis score gap, threshold margin과 Hessian 진단 결합
3. Corrected PnP 실행 전 위험을 예측하는 cheap pre-gate
4. Gate 계산비용을 같은 비용의 추가 RANSAC iteration과 비교
5. Teddy류 어려운 기록에서 conditional harm 감소 확인

C v4는 이번 단계에서 유일하게 평균 성능과 harm 감소가 동시에 관찰된 개선이다. 다만 아직 새로운 blind 기록 검증과 계산비용 정당화가 필요하다.

## 6. 개선 후보 전체 판정

| 개선 후보 | 실험 여부 | 결과 | 판단 |
| --- | --- | --- | --- |
| A residual consistency | 완료 | 행동률 극히 낮고 새 기록 손상 발생 | 기각 |
| A learned gain selector | 탐색적 group validation | 과거 기록 OOF 평균이 음수 | 공식 후보로 승격하지 않음 |
| B support 완화 | 완료 | desk2·Teddy 이득, 회고적이고 OOD safeguard 제거 | 가설 유지, 배포 보류 |
| B 과거 label 확장 | 완료 | 120 label에서도 실제 유익 행동 7개를 모두 놓침 | 현재 특징·자료로는 실패 |
| C exact mask gate | 완료 | 손상은 적지만 행동·이득이 매우 작음 | 비교군 유지 |
| C hypothesis+count gate | 완료 | 새 세 기록 평균 개선, harm 감소 | 주력 후속 후보 |
| C half-strength fallback | 완료 | 행동률과 평균이득 증가 | 계산비용·Teddy harm 추가 개선 필요 |

## 7. 다음 단계 우선순위

### 우선순위 1: C pre-gate 개발

현재 post-PnP gate의 선택 label을 사용해 corrected PnP 전에 안정성을 예측한다.

예측 대상:

- 같은 hypothesis 유지 여부
- inlier count 변화 1 이하 여부
- action-specific harm 여부

입력 후보:

- 각 correspondence의 inlier threshold margin
- top-1과 top-2 hypothesis score gap
- baseline inlier count와 spatial coverage
- correction magnitude
- Hessian 최소 고유값

비교 기준:

- 현재 post-PnP gate의 성능 상한
- 고정 half correction
- 같은 계산비용의 추가 RANSAC sampling

### 우선순위 2: B 자료 수집

모델 변경 전에 다음 label을 여러 독립 recording에서 확보한다.

- 실제 양의 intervention effect
- 실제 음의 intervention effect
- failure-time을 바꾸는 intervention
- teacher보다 learned timing이 좋은 사례
- native insertion을 밀어내는 budget opportunity cost

Hard support 대신 feature distance를 penalty 또는 confidence input으로 사용하는 후보는 이 자료 이후에 평가한다.

### 우선순위 3: A selection-conditional calibration

A는 selector가 행동한 subset에서 오차집합이 유효한지를 직접 calibration해야 한다.

필수 지표:

- acted-on subset coverage
- action rate
- conditional harm
- overall gain
- opportunity loss

Residual-consistency gate는 폐기하고, selector score 구간과 후보 종류별로 집합을 분리하는 방향이 더 타당하다.

## 8. 재현성과 제한

- v4는 v3 결과를 보고 설계한 회고적 실험이다.
- Desk2·room·plant는 선택용 historical 기록이고, Teddy·fr2_xyz·fr2_desk도 v3에서 이미 관찰된 기록이다.
- Pair·corruption·seed 반복을 독립 환경으로 세지 않는다.
- 실제 참 pose에 대한 검증된 점별 reference bound는 없다.
- A와 C의 loss는 reference-relative이다.
- B의 branch는 연구용 synchronous backend이며 실제 비동기 map optimization 비용을 포함하지 않는다.
- C gate는 추가 PnP 계산을 요구한다.
- Expanded B label의 plant 생성은 계산비용 때문에 완료하지 못했다.

## 9. 증거 파일

| 내용 | 파일 |
| --- | --- |
| 통합 summary | `results/v4_targeted/summary.json` |
| 독립 재집계 | `results/v4_targeted/audit.json` |
| A 원시 행과 summary | `results/v4_targeted/a/` |
| B 경로 결과와 summary | `results/v4_targeted/b/` |
| B 확장 label 진단 | `results/v4_b/expanded/` |
| C 원시 행과 summary | `results/v4_targeted/c/` |
| 전체 테스트 | `results/v4_targeted/test_suite.txt` |
| 구현 코드 | `slam_reliability/*_v4.py`, `experiments/*v4*.py` |

## 10. 최종 결론

이번 개선 실험은 세 방향을 같은 결론으로 수렴시켰다.

- A는 residual을 줄이는 것만으로 안전한 pose correction을 만들 수 없다.
- B는 support를 완화하면 놓쳤던 이득을 찾을 수 있지만, 현재 label과 특징으로는 그 결정을 일반화할 수 없다.
- C는 hard-estimator branch의 안정성을 이용하면 평균 pose 이득을 유지하면서 손상을 줄일 수 있다.

따라서 다음 구현 우선순위는 C의 저비용 branch-stability pre-gate다. B는 모델 확대보다 자료 수집이 먼저이고, A는 selection-conditional uncertainty calibration을 새 기록에서 다시 설계해야 한다.
