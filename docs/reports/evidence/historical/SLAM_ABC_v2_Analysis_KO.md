# SLAM A B C 개선 구현과 추가 실험 종합 분석

2026년 11월 26일, America/New_York 기준

## 1. 완료 결과와 판단

개선안의 구현, 통제 실험, 새로운 실제 RGB-D 기록 평가, 반례 수정과 결과 감사를 완료했다. 현재 결과는 모델을 복잡하게 만드는 것보다, 어떤 개입이 실제로 도움이 되고 무엇이 검증되지 않았는지를 구별하는 방향을 지지한다. 전체 SLAM 이식의 사전 조건인 강한 비교 기준 대비 구성 요소의 안정적인 이득은 충족하지 못했다.

| 방향 | 이번에 확인한 결과 | 실제 영상의 핵심 결과 | 현재 판단 |
| --- | --- | --- | --- |
| A | 통제 조건에서 기하 정보와 전체 잔차 사용의 이득, 최종 행동 위험 검증 | 동결 정책은 무보정. 기하 ridge는 desk2 +3.15%, room -4.05%, plant +1.98% 손실 감소 | 기하·참조 불확실성 검증은 유지하고 full 행렬의 우위 주장은 보류 |
| B | 긴 horizon이 숨겨진 양·음 효과를 드러냄. 정책 반복의 실패도 확인 | Raw primary의 risk 대비 평균 +1.3656초는 plant에 집중. Room 실패 20개, pi2 실패 합계 225개 | 평균 개선과 신뢰성 개선을 분리. 현재 gate는 표본 수 때문에 어떤 후보도 통과 불가 |
| C | 정상 입력에서 exact identity, anchor offset 식별성과 수치 안정성 확보 | Gate는 k=0을 보존하지만 k=1에서 room·plant의 weighted pose loss 악화 | 정상 입력 비개입 성질은 유지. Proxy·자세·sampling 경로의 연결을 연구 대상으로 좁힘 |

A의 통제 실험에서 약 70% 감소했다는 수치는 실제 영상 성능 향상이 아니다. B의 raw 후보가 한 기록에서 좋아진 것도 장기 horizon이나 history 모델의 성공으로 귀속할 수 없다. C의 추가 오염 제거와 실제 자세 개선도 일치하지 않았다. 세 방향을 합친 전체 시스템 이득이나 결합 안전 보장을 얻었다고 주장하지 않는다.

완료 범위는 수학적 핵심, 연구용 ORB/PnP backend에 연결한 개선 알고리즘, 새 기록 평가와 재현 가능한 증거다. native ORB-SLAM3의 BA·루프 폐쇄·IMU·실제 비동기 지도 갱신으로 확장하는 단계는 사전 조건이 충족되지 않아 진행하지 않았다. 이 판단은 결과를 본 뒤 생략한 조건이 아니라 `protocol_v2.json`에 먼저 정한 조건에 따른다.

이 보고서의 성능 수치는 제공한 코드와 원시 결과에서 계산했다. 외부 논문은 방법의 근거와 선행연구의 범위를 설명하는 데 사용하며, 이 실험의 수치를 해당 논문의 성과로 인용하지 않는다. 결과 파일의 경로는 함께 제공하는 구현 패키지 기준이다. 초기 결과와 수정 전 시도는 삭제하지 않았다.

## 2. 무엇을 바꾸고 무엇을 보존했는가

초기 구현에서 드러난 문제를 다음과 같이 구현과 실험으로 연결했다. 새 구조를 추가한 것과 실제 성능이 개선된 것은 별도로 판단했다.

| 방향 | 초기 문제 | 실행한 수정 | 직접 확인할 증거 |
| --- | --- | --- | --- |
| A | pooled moment가 달라지는 기하를 충분히 표현하지 못함 | 공동 raw moment에서 현재 J에 따른 C와 M 구성, 기하를 사용하는 회귀 추가 | `a_v2.py`, `v2_a/synthetic_route_metrics.csv` |
| A | full 행렬의 이득이 단순 회귀보다 좋은지 불명확 | 전체 잔차 회귀와 Gz만 쓰는 회귀를 같은 물리적 cap에서 비교 | `v2_a/rgbd/development_scores.csv`, `test_pair_metrics.csv` |
| A | 관측 의존 cap 뒤에 고정 Q의 기대 보장을 적용하는 문제 | 최종 행동에 대한 reference 오차 하한, 경로 단위 고정 후보 검증 | `v2_a/METHOD.md`, `synthetic_calibration.csv` |
| B | 20 frame의 짧은 결과에서 효과가 대부분 0 | 동일한 paired rollout의 20·60·잔여 전체 구간을 비교 | `v2_b/synthetic/paired_effects.csv`, `v2_b/rgbd/horizon_diagnostics.json` |
| B | native에서 얻은 단발 효과를 반복 정책에 옮김 | 첫 정책이 방문한 상태와 같은 continuation으로 두 번째 정책 학습 | `b_v2.py`, `frozen_pretest.json` |
| B | 과거 정보와 모델 차수, 비용 차이가 혼재 | 같은 선형 모델의 feature × horizon 비교, 별도 quadratic 기준, 같은 추가 keyframe 상한 | `v2_b/IMPLEMENTATION.md`, `route_results.csv` |
| C | 정상 입력에서도 절편으로 보정할 수 있음 | 알려진 k=0 경계, anchor 공통 offset을 분리한 모형 | `c_v2.py`, `saved_design_audit.json` |
| C | bounded leakage를 무조건 반경 안에 있다고 가정 | B를 exact nuisance로 넣는 joint GLS, 반경 밖·loading 오지정 비교 | `controlled_results.csv` |
| C | 같은 anchor 수에서 선택 설계의 효과가 불명확 | uniform·정보량·pose Jacobian 기반 설계 비교 | `anchor_selections.csv`, `real_fit_record.json` |
| C | pixel 개선이 자세 개선으로 이어지는지 불명확 | 실제 PnP, sampling 변동 감사, 고정 inlier 진단, 정상 입력 손상 확인 | `real_test_{recording}.csv`, `real_historical_diagnostic.csv` |
| 공통 | 같은 시험 기록에 반복 적응할 위험 | 별도 calibration 두 기록과 새로운 test 세 기록, 고정 모형·정책 기록 | `protocol_v2.json`, 각 frozen 파일 |

원본 ZIP의 SHA-256은 `f9794cbc7287640ca9db76c38278848ac25d1421de9bf0f73be0a95362e8af37`이다. 원본 111개 파일은 변경하지 않았다. v2는 별도 작업본에 구현했으며, 기존 `c_correction.py`의 수치 선형대수만 실제 반례에 맞춰 수정했다. A와 B의 기존 핵심 모듈, 기존 RGB-D backend, 초기 모델과 초기 결과는 유지했다. 새 README에는 현재 재현 절차를 정리하고, 기존 README와 보고서는 그대로 보존했다.

## 3. 자료와 평가 계약

### 3.1 실제 RGB-D 기록

TUM RGB-D 공식 자료에서 RGB를 세 frame마다 하나씩 최대 240개 선택하고, 가장 가까운 depth와 20 ms 이내에서 연결했다. 초기 xyz·rpy·desk는 원래 선택 frame의 hash와 archive identity를 재사용했다. 새 기록은 미리 고정한 시간 순서와 stride로 선택했으며, 자세 오차를 보고 구간을 골라내지 않았다. 자료 출처와 사용 조건은 [TUM 공식 다운로드](https://cvg.cit.tum.de/data/datasets/rgbd-dataset/download) 및 [공식 데이터셋 안내](https://cvg.cit.tum.de/data/datasets/rgbd-dataset)에 따른다.

| 역할 | 기록 | Frame 수 | 인접 pair 수 | 해석 |
| --- | --- | ---: | ---: | --- |
| 학습 | xyz | 240 | 239 | 새 후보의 학습 자료 |
| 개발 | rpy | 240 | 239 | penalty·강도·margin·후보 선택 |
| 별도 보정 | floor | 240 | 239 | 경험적 guard 또는 명목 경계 계산 |
| 별도 보정 | 360 | 240 | 239 | 경험적 guard 또는 명목 경계 계산 |
| 새 시험 | desk2 | 214 | 213 | 이전 pilot에서 사용하지 않은 기록 |
| 새 시험 | room | 240 | 239 | 이전 pilot에서 사용하지 않은 기록 |
| 새 시험 | plant | 240 | 239 | 이전 pilot에서 사용하지 않은 기록 |
| 기존 진단 | desk | 199 | 198 | 과거 결과 및 C의 원인 분해 진단 |

새 시험은 691개 인접 pair다. 이는 같은 Freiburg1 촬영군의 별도 기록 세 개다. frame·오염 변형·label seed·RANSAC seed를 독립적인 새 환경으로 세지 않는다. 실제 기록 세 개에 대한 pair bootstrap으로 광범위한 환경 일반화 신뢰구간을 만들지 않았다.

별도 보정 기록이 두 개뿐이므로 실제 영상에 유용한 분포 무관 양의 개선 인증을 기대하기 어렵다. 특히 TUM reference의 검증된 점별 오차 상계가 없으므로, reference에 대한 개선을 true pose에 대한 안전 보장으로 바꾸지 않는다. A와 C의 실제 guard는 경험적 검토이고, B의 명목 Hoeffding 경계는 기권을 유도하는 보수적 계산으로 구분한다.

원래 영상 입력의 복원도 확인했다. xyz의 기존 717행과 rpy의 기존 유효 711행에서 행 순서·오염 조건·context가 같았다. e0의 최대 절대 차이는 각각 약 1.37e-9, 4.47e-9, z의 최대 차이는 약 3.11e-6, 2.40e-6이었다. 이는 작은 수치 차이를 보이는 재현이며 bitwise 동일이라고 표현하지 않는다. 근거는 `results/v2_input_reproduction.json`이다.

### 3.2 서로 다른 지표와 실패 처리

A는 ROI를 제외한 기준 PnP에 대한 상대 자세 보정을 평가한다. 기본 손실은 translation 제곱 오차에 rotation radian 제곱 오차의 0.1배를 더한다. 최대 보정량은 translation 0.03 m, rotation 0.05 rad다. 각 pair에 0·3·9 px 오염 변형을 두어 새 시험 입력은 2,073행이다. desk2의 한 pair는 reference가 없어 세 변형 모두 RMSE 분모에서는 빠지지만 전체 입력 수와 qualified fraction에는 남는다.

B는 처음의 공통 좌표계에서 누적되는 추적을 평가한다. 최초로 reference 정렬이 가능한 공통 시작 frame부터 위치 5 cm와 회전 5도를 함께 만족한 시간의 합이 주 지표다. 모든 정책에서 같은 시작점·종료시각을 사용하며, 평가가 시작된 뒤의 실패 구간을 전체 시간에서 제거하지 않는다. 초기 좌표 정렬용 reference는 정책 입력에 넣지 않는다. 추가 keyframe 상한은 평가 frame 수의 20%다. 이 상한이 같아도 실제 추가 횟수, native keyframe 수, 총 keyframe 수는 달라질 수 있다.

C는 매칭 후 인위적으로 추가한 pixel bias를 수정하고 실제 PnP를 다시 실행한다. 선택용 손실은 유효 자세 손실을 1에서 절단하고, 실패나 reference 부재에는 1을 부과한다. 선택용 bounded loss 외에 절단하지 않은 RMSE, 실패 수, pixel MSE와 pair별 손상도 함께 보고한다. 원래 검출 pixel을 추가 오염의 기준으로 사용하며, 자연 feature 오차의 ground truth라고 간주하지 않는다.

따라서 A의 손실 감소율, B의 사용 가능한 시간, C의 pixel MSE를 하나의 공통 점수로 합치지 않는다.

## 4. A: 기하 조건부 복원과 최종 행동 검증

### 4.1 알고리즘에서 실제로 강화한 부분

잔차를 z = -Je + nu로 놓고, e와 nu의 공동 raw moment를 추정한다. 평균을 제거하지 않아 편향과 공유 오차를 유지한다. P = E[eeᵀ], R = E[nu eᵀ], V = E[nu nuᵀ]이면 다음과 같이 현재 기하 J를 반영할 수 있다.

\[
C(J)=-JP+R,\qquad
M(J)=JPJ^\top-JR^\top-RJ^\top+V.
\]

공동 Gram moment를 사용하므로 서로 일관되지 않은 C와 M을 따로 맞추는 문제를 줄인다. 다만 실제 영상에서 P·R·V는 학습 기록을 모아 얻은 구조적 모형이다. 이를 실제 조건부 moment의 정답이나 coverage가 검증된 불확실성 집합이라고 부르지 않는다.

비교 후보에는 pooled 및 기하 조건부 diagonal/full, 전체 z를 쓰는 ridge, Gz만 쓰는 ridge, 기하 정보와 z를 함께 쓰는 ridge가 들어간다. full Q는 PSD contraction과 trace 제약을 유지한다. ridge는 같은 물리적 cap만 공유하며 PSD·trace 제약은 갖지 않는다. 따라서 ridge가 이기면 더 넓은 함수 클래스나 잔차 정보 사용의 이득일 수 있으며, 동일 제약 안에서 full solver가 잘못 풀렸다는 뜻은 아니다.

최종 행동 d의 translation·rotation cap이 현재 z에 의존할 때, 고정 Q의 기대 손실식을 사후 Q에 단순 대입하지 않는다. 통제 생성기에서 reference chart 오차의 weighted norm 상계 eta가 알려져 있으면, product pose update와 해당 등방 rotation 손실에 대해 다음 점별 하한을 사용한다.

\[
g_{\rm lower}
=-2e_{\rm ref}^{\top}Wd-d^{\top}Wd-2\eta\lVert d\rVert_W.
\]

여기서 d는 cap까지 적용한 최종 행동이다. 통제 실험에서는 이 하한의 모집단 평균과 큰 손상 비율을 경로 단위로 검증한다. 한 경로 안의 frame은 상관돼 있으므로 경로 평균을 독립 통계 단위로 사용한다. 후보별 두 경계에 Bonferroni 배분을 적용한 empirical Bernstein 검증은 [Maurer와 Pontil, 2009](https://arxiv.org/abs/0907.3740)의 유계 독립 표본 경계를 사용한다. 이 부품 자체를 새로운 통계 정리로 주장하지 않는다.

### 4.2 통제 실험 결과

학습 seed 3개, 기하 조건 2개, reference 수준 3개를 실행했다. 각 경우 학습 128경로, 별도 calibration 1,024경로, 시험 128경로, shift 128경로이며 경로당 24 frame이다. 같은 seed와 기하에서 reference 세 수준은 같은 물리적 경로에 대한 민감도 변형이다. 아래 시험 수치는 세 fitted model의 384경로 결과를 모은 기술적 집계다. 학습 seed의 불확실성까지 포괄하는 새 환경 신뢰구간이 아니다.

| 정확한 reference 조건 | 고정 기하 손실 감소 | 변화 기하 손실 감소 |
| --- | ---: | ---: |
| 전체 z ridge | 68.226% | -0.443% |
| 기하별 전체 z ridge | 고정 기하와 같은 입력 구조 | 70.311% |
| Gz만 보는 ridge | 32.908% | 40.152% |
| pooled full Q | 57.153% | 14.091% |
| 기하 조건부 full Q | 고정 기하와 같은 moment 구조 | 61.873% |

근거는 `results/v2_a/synthetic_summary.json`과 `synthetic_route_metrics.csv`다. 변화 기하 실험은 알려진 네 개의 기하 template을 사용한다. 연속적으로 변하는 미관측 기하까지 일반화했다고 해석하지 않는다.

이 통제 생성기는 Gz로 압축하면 사라지는 z의 뒤쪽 성분에 공유 noise에 관한 보조 정보를 의도적으로 넣었다. 전체 잔차 사용이 유리할 수 있는 기전을 시험한 설계다. 약 68%와 33%의 차이를 자연 카메라의 모든 잔차에서 성립하는 일반적 우위로 해석하지 않는다.

고정 기하에서 전체 z 회귀가 Gz 회귀보다 좋았고, 변화 기하에서는 기하를 무시한 회귀가 오히려 악화됐다. 현재 결과는 잔차 정보와 기하 조건화가 모두 중요하다는 생성기 내 증거다. full 행렬을 쓰는 것만으로 두 요구가 충족되지는 않았다.

선택된 정책의 정확한 reference 조건 손실 감소는 고정 기하 68.226%, 변화 기하 70.311%였다. reference 수준 0.1에서는 68.088%, 70.183%였다. 수준 1.4에서는 모든 seed가 무보정을 선택했다. 이때 위험한 ridge를 그대로 쓰면 손실이 고정 기하 약 76.96%, 변화 기하 약 80.45% 증가했다. 반면 변화 기하의 full 후보는 약 11.89% 개선했는데도 gate가 기권했다. 안전장치의 손상 회피와 기회손실을 함께 보여주는 결과다.

선택된 정책이 모든 frame에서 안전한 것은 아니다. 정확한 reference의 IID 시험에서도 손상이 있는 frame 비율은 고정 기하 약 2.91%, 변화 기하 약 1.62%였다. 관찰된 손실 0.001 초과의 큰 손상 비율이 0이었다. 변화 기하 shift에서는 평균 개선이 28.376%로 줄고, 손상 frame이 27.77%, 큰 손상이 11.62%로 늘었다. 원래 calibration과 같은 생성 분포라는 가정이 깨지므로 해당 shift에 인증을 이전하지 않는다.

명목 95%는 하나의 fitted model과 고정된 후보군의 경로 모집단 평균 및 큰 손상 비율에 대한 범위다. 18개 학습 조건 전체에 대한 동시 95%, 모든 frame의 무손상, 실제 TUM의 true pose 보장이 아니다. 실제 하한 위반의 최대 수치값은 약 5.42e-19, feasibility 실패는 0이었다. optimizer의 최대 FW gap은 약 4.34e-8이어서 모든 문제를 exact optimum으로 표현하지 않는다.

추가 원인 진단에서 변화 기하의 정확한 moment를 넣은 full Q 감소율은 62.035%, 학습 moment는 61.873%였다. 이 full Q는 cap 이전 quadratic surrogate를 알려진 moment로 푼 후보이며, cap 이후 실제 손실의 전역 최적값이나 회귀 성능의 상한이 아니다. 회귀의 70.311%와의 격차가 moment 추정 오차만으로 설명되지는 않았다. 이 진단은 본 시험 뒤에 수행한 설명용 계산이며, 새로 고른 primary 정책이나 새로운 blind test 결과로 취급하지 않는다.

### 4.3 새 실제 영상 결과

새 후보는 xyz에서 학습하고 rpy에서 penalty와 보정 강도를 선택했다. 전체 z 회귀는 lambda 1·alpha 0.25, Gz와 기하 회귀는 lambda 0.001·alpha 0.5, 기하 diagonal/full은 alpha 0.25로 고정됐다. floor와 360에서는 각 기록의 평균 이득이 0 이상이고 큰 손상 비율이 15% 이하일 때만 활성 후보를 허용했다.

모든 비영 후보가 floor에서는 악화되고 360에서는 개선됐다. 기존 robust full은 두 기록에서 모두 무보정이었다. 따라서 최종 선택은 none이었고, 이 규칙을 새 시험 결과에 맞춰 완화하지 않았다. 아래는 동일한 기준 자세 대비 calibration 손실 감소율이다.

| 후보 | floor | 360 |
| --- | --- | --- |
| 전체 z ridge | -0.4633% | +0.0249% |
| Gz ridge | -6.1086% | +0.1773% |
| 기하 ridge | -21.1315% | +0.1444% |
| 기하 diagonal Q | -1.2300% | +0.0960% |
| 기하 full Q | -2.5655% | +0.0684% |

Floor의 기준 손실은 약 1.52e-5, 360은 약 0.007866이었다. floor의 절대 손상값만 작다고 해서 사소한 손상으로 처리할 수 없다. 기하 회귀는 floor에서 약 21.13% 악화했고, 360의 추가 개선은 약 0.144%였다. 정밀한 기록에서의 손상과 어려운 기록에서의 작은 추가 이득 사이의 교환이었다.

새 시험의 손실 감소율은 다음과 같다. 각 기록 안에서 0·3·9 px 조건을 같은 비중으로 집계했으며, 양수는 ROI 제외 기준보다 개선, 음수는 악화다. 이 오염 혼합을 실제 배포 환경의 오염 확률로 해석하지 않는다.

| 후보 | desk2 | room | plant |
| --- | --- | --- | --- |
| 최종 무보정 정책 | +0.0000% | +0.0000% | +0.0000% |
| 전체 z ridge | +0.1572% | -0.1698% | +0.0939% |
| Gz ridge | +2.1493% | -3.1110% | +2.6273% |
| 기하 ridge | +3.1528% | -4.0509% | +1.9755% |
| 기하 diagonal Q | -0.0315% | -0.0213% | +0.4987% |
| 기하 full Q | -0.1027% | -0.0843% | +0.9296% |
| 기존 diagonal | +0.8182% | -0.1142% | +1.2120% |
| 기존 full | +0.6328% | -0.8165% | +1.0066% |
| 기존 robust full | +0.0000% | +0.0000% | +0.0000% |
| 고정 0.5 복원 | -46.0932% | -62.1656% | -6.1100% |
| 전체 대응점 PnP | -340.8610% | -441.1565% | -730.8275% |

최종 동결 정책은 모든 행에서 원래 ROI 제외 자세와 정확히 같았다. 기하 ridge와 Gz ridge는 desk2·plant에서 일부 이득을 보였지만 room에서 악화됐다. 기하 full은 기존 diagonal보다 일관되게 좋지 않았고, 더 복잡한 행렬이 실영상 성능을 개선했다는 근거는 확보하지 못했다.

전체 대응점 PnP와 고정 복원의 평균 악화는 오염 조건에 의존한다. 오염이 없을 때의 성능과 섞어 해석하지 않도록 조건별 결과도 제시한다.

전체 대응점 PnP는 별도 추정기 비교군이며, Q·ridge 보정 후보와 같은 0.03 m·0.05 rad action cap을 공유하지 않는다. 그 비교를 동일한 허용 보정량 안에서의 함수 클래스 비교로 읽지 않는다.

| 기록 | 비교 방법 | 0 px | 3 px | 9 px |
| --- | --- | --- | --- | --- |
| desk2 | 전체 대응점 PnP | +28.777% | -132.938% | -918.422% |
| desk2 | 고정 0.5 복원 | +1.195% | -25.623% | -113.851% |
| room | 전체 대응점 PnP | +30.871% | -242.102% | -1112.239% |
| room | 고정 0.5 복원 | -1.463% | -45.317% | -139.717% |
| plant | 전체 대응점 PnP | +38.059% | -245.609% | -1984.932% |
| plant | 고정 0.5 복원 | +33.691% | +13.409% | -65.430% |

기하 ridge의 손상 행 비율은 desk2 49.53%, room 58.86%, plant 51.19%였다. 큰 손상은 각각 0·5·1행이었다. 평균 이득이 일부 기록에서 양수여도 frame별 비악화는 성립하지 않는다. 같은 원본 pair의 세 오염 변형이 포함된 수치이며 이들을 독립 환경으로 세지 않는다.

새 시험에서 추정 실패는 0이었다. desk2의 reference 부재 세 변형은 전체 639행에 남았고 유효 loss/RMSE 분모는 636행이었다. room과 plant는 각각 717행 모두 reference가 있었다. 실제 영상에는 검증된 reference 오차 bound가 없어 통제 실험의 확률적 인증을 적용하지 않았다.

Solver feasibility 위반은 없었으나 목표 gap 1e-9를 넘은 횟수는 geometry full 617/2,073회, legacy full 621/2,073회였다. 최대 gap은 약 3.24e-7이었다. 따라서 이것은 고정된 계산 예산에서 얻은 후보의 비교이며, 완전히 수렴한 모든 full optimizer의 최적 성능을 부정하는 결과는 아니다. 공유 호스트에서 task당 중앙 경과시간은 기하 diagonal 약 12.6 ms, 기하 full 약 392.5 ms, 기존 full 약 334.5 ms였다. 동시 실행과 upstream 비용을 포함하지 않은 진단값이며 실시간 latency나 speedup 주장이 아니다.

근거는 `results/v2_a/rgbd/summary.json`, `test_pair_metrics.csv`, `test_solver_diagnostics.csv`, `results/v2_a/analysis_sequence_metrics.csv`다.

### 4.4 A의 연구 판단

통제 조건에서 설득력 있는 주장은 기하와 잔차 정보의 필요성, cap 이후 행동 검증의 올바른 대상, reference 불확실성에 따른 기권의 효과다. 행렬의 크기를 늘리거나 불확실성 반경을 줄였다는 사실만으로 성능 기여를 주장할 수는 없다. 실제 후보를 비교할 때는 ridge의 더 넓은 feasible class, 기록별 이질성, solver 비용과 기권의 기회손실을 함께 보여줘야 한다.

온라인 어댑터는 z·G·J·context만 받아 동결된 후보의 행동을 계산한다. reference와 e0는 학습·선택·평가에만 사용한다. 입력 기하를 이미 계산한 뒤 기권하는 경로이므로 upstream 매칭이나 기하 처리 비용을 절약했다고 주장하지 않는다.

## 5. B: 장기 효과, 정책 일치와 비용 비교

### 5.1 구현한 개입과 정보 조건

추가 keyframe은 현재 추정 자세를 복사해 새 기준 frame으로 삼는다. 이미 쌓인 drift를 0으로 되돌리지 않는다. 개선 가능성은 이후 registration이 더 나빠지는 것을 예방하는 데 있다. 통제 생성기도 같은 tracker와 개입 연산을 사용하도록 수정했지만, 그 오차 과정은 연구자가 지정한 observation 수준 모형이며 실제 영상이나 물리적으로 보정한 SLAM simulator는 아니다.

개입 효과는 같은 상태에서 한 번 개입한 분기와 개입하지 않은 분기가 이후 같은 정책 pi를 따를 때의 결과 차이로 정의한다.

\[
D^{\pi}_{t,H}
=Y^{1\to\pi}_{t:t+H}-Y^{0\to\pi}_{t:t+H}.
\]

20·60·잔여 전체 구간의 label은 동일한 full paired trajectory의 prefix에서 계산한다. 두 분기는 같은 종료시각과 동일한 분기 직전 잔여 예산·전체 상한에서 시작한다. 첫 개입의 비용도 상한에 포함하므로, 개입 분기는 이후 사용할 수 있는 횟수가 한 회 줄어든다. 첫 정책이 방문한 상태에서 다시 label을 만들 때도 두 분기가 같은 첫 정책을 continuation으로 사용한다. 이 정의를 지켜도 반복 정책의 성능이 단조 증가한다는 정리는 성립하지 않는다.

기본 feature와 history feature를 같은 선형 ridge에서 비교하고, quadratic 20 frame 모델은 별도 함수 클래스 비교로 남겼다. history 입력은 과거 추정 운동, residual·inlier 추세, 누적 이동, 현재 기하, 남은 예산과 종료까지의 길이를 묶은 입력이다. 따라서 결과를 과거 정보만의 순수한 인과 효과로 해석하지 않는다. 종료까지의 길이는 유한 mission에서 알고 있다고 가정한 metadata이며, 미래 영상이나 reference를 온라인 feature로 넣은 것은 아니다.

### 5.2 통제 실험 결과

학습 14경로, 개발 6경로, 별도 calibration 16경로, 시험 24경로, shift 12경로를 사용했다. 경로는 180 frame, 평가 시간은 17.9초다. 추가 keyframe 상한은 모든 정책에서 35회다.

| 정책 | 시험의 정확도 충족 시간 초 | Shift 초 | 시험 총 keyframe 평균 |
| --- | ---: | ---: | ---: |
| Native | 6.2917 | 5.0417 | 23.000 |
| Risk rule | 6.9708 | 6.0000 | 30.375 |
| Age-4 | 10.3250 | 9.2750 | 40.000 |
| Aggressive | 10.6917 | 8.9833 | 49.000 |
| Base linear, 20 frame | 10.6917 | 8.9833 | 49.000 |
| Base linear, 60 frame | 10.5292 | 9.5583 | 42.917 |
| Base linear, full | 10.3250 | 9.2750 | 40.000 |
| History linear, 20 frame | 10.1708 | 8.5333 | 46.125 |
| History linear, 60 frame | 10.9000 | 8.8417 | 45.000 |
| History full pi1, 개발에서 선택 | 10.6583 | 9.0083 | 44.917 |
| History full pi2 | 8.3583 | 5.3667 | 47.250 |

근거는 `results/v2_b/synthetic/route_results.csv`다. 시험에서 가장 높은 값을 보고 primary를 바꾸지 않았다. 개발에서 선택한 history full pi1은 native보다 4.3667초 좋지만 age-4 대비 평균 차이는 0.3333초, 경로 bootstrap의 기술적 95% 구간은 [-0.5126, 1.1668]초였다. 24경로 중 11승·11패·2무였다. 더 많은 총 keyframe을 썼고 aggressive의 평균 시간보다도 낮아 강한 규칙에 대한 뚜렷한 우위를 확인하지 못했다.

Shift에서 primary의 age-4 대비 차이는 -0.2667초, 기술적 구간은 [-1.6667, 1.1000]초였다. pi2는 IID와 shift 모두 pi1보다 나빴다. 모델과 고정 정책의 모든 결과를 남겼으며, 정책 반복이나 horizon 증가를 성능 개선의 대리 지표로 삼지 않았다.

긴 horizon은 label의 정보를 늘렸다. Native continuation의 322 checkpoint에서 효과 0은 20 frame 기준 286개에서 full 기준 218개로 감소했다. Pi1 방문 상태의 158 checkpoint에서는 133개에서 24개로 감소했다. 그러나 full 효과의 평균은 후자에서 -0.1044초였다. 짧은 창이 숨긴 효과 중에는 손상도 포함된다.

독립 calibration 경로의 whole-policy normalized gain에 대한 유한 후보 Hoeffding gate는 여덟 learned 후보 모두를 기각해 age-4를 유지했다. 여기에는 더 근본적인 한계가 있었다. 후보 수 8, alpha 0.05와 [-1, 1] 이득 범위에서 Hoeffding 벌점은 sqrt(2 log(8/0.05)/n)이다. 통제 calibration 16경로의 벌점은 0.79649인데, 같은 baseline에서 완벽하게 추적하는 후보라도 가능한 평균 이득 상한은 0.42668이었다. 실제 calibration 두 기록은 벌점 2.25281, 완벽한 후보의 상한 0.78463이었다. 두 경우 모두 어떤 후보도 이 gate를 통과할 수 없는 설계였다.

따라서 이 기권을 learned 정책의 위험을 유익하게 구분했거나 안전성을 실증한 결과로 해석하지 않는다. 현재 표본 수와 유계 경계로는 정보가 부족해 fallback이 필연적이었다. 이 진단은 후보 수·calibration baseline·공식에서 다시 계산했으며, 결과를 본 뒤 기준을 완화해 통과시키지 않았다. Bootstrap 구간은 한 fitted model의 시험 경로에 대한 기술적 구간이며, 학습 데이터와 seed를 모두 다시 뽑았을 때의 불확실성까지 포함하지 않는다.

Gate의 비교 대상은 개발 자료에서 고른 fixed fallback이다. 이 fallback 자체가 native보다 안전하거나 우수하다는 보장은 붙이지 않는다. Margin 아래에서 실행하는 개별 행동 fallback과 calibration이 고른 전체 정책 fallback도 서로 다른 수준의 선택이다.

### 5.3 새 실제 영상 결과

실제 개발에서 선택된 raw primary는 새로운 history/full 모델이 아니라 base quadratic 20 frame 모델이었다. calibration gate는 모든 learned 후보를 기각하고 risk rule을 유지했다. 위에서 계산한 것처럼 이 gate는 표본 수 때문에 어떤 후보도 통과할 수 없었으므로, gate의 기권과 raw 후보의 성능을 분리해서 보고한다.

표의 시간은 정확도 기준을 만족한 초이며, 실패와 총 keyframe의 순서는 desk2 / room / plant다. 각 기록의 전체 평가 시간은 21.3050 / 23.9037 / 23.9081초였다. 같은 기록 안에서 모든 정책의 추가 keyframe 상한은 42 / 47 / 47회로 같았다.

| 정책 | desk2 초 | room 초 | plant 초 | 추적 실패 frame | 총 keyframe |
| --- | --- | --- | --- | --- | --- |
| Native | 1.5040 | 0.7000 | 1.0005 | 0 / 20 / 0 | 47 / 36 / 41 |
| Risk, gate 최종 선택 | 1.7040 | 1.2000 | 0.8004 | 0 / 0 / 0 | 65 / 60 / 60 |
| Age-4 | 1.5001 | 1.0001 | 1.0005 | 0 / 0 / 0 | 62 / 60 / 63 |
| Aggressive | 2.2041 | 1.4995 | 1.0003 | 0 / 0 / 0 | 74 / 70 / 72 |
| 기존 v1, 같은 추가 상한 | 1.8039 | 1.0998 | 0.9004 | 0 / 0 / 0 | 68 / 66 / 68 |
| Raw primary, quadratic 20 | 1.8039 | 1.0998 | 4.8975 | 0 / 20 / 0 | 69 / 63 / 66 |
| History full pi1 | 1.2038 | 1.2000 | 1.0005 | 0 / 20 / 0 | 68 / 61 / 68 |
| History full pi2 | 1.5040 | 0.7000 | 1.0005 | 87 / 138 / 0 | 32 / 19 / 44 |

Raw primary의 risk 대비 차이는 +0.0999 / -0.1002 / +4.0971초였다. 기록을 같은 비중으로 평균하면 +1.3656초지만 개선은 plant에 집중됐다. Native 대비 평균 +1.5322초, aggressive 대비 +1.0324초, 기존 v1 대비 +1.3323초였다. Aggressive와는 1승·2패, v1과는 plant에서만 1승·나머지 2동률이다. 세 기록의 합산 평가 시간 중 raw primary가 정확도 조건을 만족한 비율은 11.29%였으므로, 실용적으로 충분한 추적 품질을 얻었다고 말할 수 없다.

Room에서 raw primary는 20개 추적 실패가 있었지만 risk와 기존 v1은 0이었다. History full pi2는 desk2에서 87개, room에서 138개, 합계 225개 추적 실패를 보였다. Pi2의 room 위치 RMSE가 유효 추정에서 약 0.208 m로 raw primary의 약 0.466 m보다 작다는 사실만으로 pi2를 우수하다고 평가하면 실패한 frame을 숨기는 셈이다. 전체 시간과 실패 분모를 함께 보는 것이 필요했다.

동일 선형 모델 안에서도 history full은 base full보다 평균 0.1002초 낮았고, history 20 frame보다 평균 0.5666초 낮았다. 후자보다 세 기록 모두 나빴다. 따라서 과거 상태 추가나 horizon 증가를 이번 실제 영상 성능 향상의 원인으로 주장하지 않는다. 개발에서 최고였던 fixed 방법은 fallback 선택군 밖의 aggressive였으므로 그 비교도 표에서 제외하지 않았다.

추가 상한이 같아도 실현된 비용은 다르다. Raw primary의 총 keyframe은 69 / 63 / 66개, risk는 65 / 60 / 60개였다. 같은 성능을 공짜로 얻은 비교가 아니다. Risk 자체도 native보다 보장된 개선 정책은 아니다. rpy에서 risk가 native보다 늘린 시간은 약 0.00443초였고 추가 keyframe 23개를 사용했다. 이 한 개발 기록의 작은 차이를 광범위한 우위로 해석하지 않는다.

기존 v1 비교군에는 같은 추가 keyframe 상한을 적용했다. 원래 v1과의 행동이 바뀔 수 있어 이름을 `v1_frozen_budgetcap`으로 구분했다. 새 label 수와 v1 label 수도 다르므로 이 비교는 유용한 고정 기준이지만 변경 하나의 순수 효과를 측정한 ablation은 아니다.

근거는 `results/v2_b/rgbd/route_results.csv`, `frame_results.csv`, `summary.json` 및 `additional_analysis.json`이다. 실제 세 기록에 대해 모집단 신뢰구간이나 안전 인증을 주장하지 않는다.

### 5.4 B의 연구 판단

실제 xyz에서 같은 native checkpoint 29개를 비교하면 0 효과가 20 frame의 21개에서 full의 15개로 줄었고, 평균 효과는 +0.06888초에서 -0.18642초로 바뀌었다. Pi1 방문 checkpoint 30개에서는 0 효과가 15개에서 10개로 줄고, 평균은 +0.00309초에서 -0.75733초로 바뀌었다. 긴 label이 더 많은 의사결정 결과를 드러내는 것과 그 결과가 유익한 것은 별개다.

새 후보군은 같은 29개 native checkpoint를 사용하므로 feature·horizon 후보끼리 label 수는 맞췄다. Pi2는 정책별 방문 상태 30개를 사용한다. 기존 v1 frozen 모델은 stride 2에서 얻은 87개 label로 학습됐고, v2는 stride 6이므로 v1과 v2의 차이를 알고리즘 변경만의 효과로 주장하지 않는다. 특히 29개 label에 quadratic parameter 36개를 맞추는 것은 ridge를 사용해도 데이터가 충분하다는 증거가 아니다.

동일한 추가 keyframe 상한은 완전한 비용 통제가 아니다. 새 keyframe이 native 삽입 빈도도 바꾸기 때문이다. 현재 backend는 BA map을 유지하지 않아 keyframe 수 자체가 실제 지도 최적화 비용도 아니다. 다음 연구 판단에서 필요한 것은 학습 모델의 복잡도보다, 반복 개입의 실제 비용·상태 변화·반영 지연이 관측되는 backend와 그에 맞춘 전체 정책 평가다. 이번 pilot에는 측정한 native 비동기 deadline이나 새로운 시스템 속도 개선 주장이 없다.

## 6. C: 정상 입력 경계와 nuisance 분리

### 6.1 식별성과 정상 입력의 구분

기본 선형 관측 모형은 y = Hw + Nnu + Bu + epsilon이다. N은 정확히 제거할 reference 오차, B는 주어진 leakage 방향, epsilon은 covariance로 모델링한 확률 오차다. 이 구조가 틀리면 GLS나 minimax optimizer가 정확히 풀려도 실제 오차가 보장되지 않는다.

이번 수정에서는 인위적 추가 오염이 k=0에서 정확히 0이라는 조건을 명시했다. feature는 [1, k, kx_norm, ky_norm, kz/4]이며 x_norm·y_norm은 camera intrinsic으로 정규화한 source pixel 좌표, z는 source depth다. 기존 모델의 물리적 절편을 없애고, anchor의 공통 offset을 nuisance에 별도로 넣는다. 이때 알아야 할 점이 있다. 저장된 설계에는 intercept = group nuisance 합 + anchor indicator라는 정확한 선형 관계가 있다. 따라서 물리적 절편을 없애고 anchor offset을 추가하는 것은 slope 추정에서는 재매개화가 될 수 있다.

실제 저장된 다섯 설계에서 이 관계의 잔차는 0, 신규 signal rank는 4/4, joint 설계 rank는 70/70이었다. 기존 방법과 zero-offset 모형의 slope 차이는 최대 약 3.78e-14였다. 따라서 이를 새로운 slope 학습 성능으로 주장하지 않는다. 실제로는 모든 k에서 온라인 보정의 절편항을 제거하며, 특히 k=0에서 무보정과 같아진다.

정상 입력에서 추가 오염이 없다는 사실이 자연 feature 오차까지 없다는 뜻은 아니다. k는 이 실험에서 알고 있는 주입 강도다. 알 수 없는 자연 오염을 감지하는 능력은 이번 결과에 포함되지 않는다.

### 6.2 leakage와 anchor 설계

bounded 모형은 주어진 scalar loading b에 대해 covariance를 Sigma + rho²bbᵀ로 확장하는 것과 동등한 선형 위험 문제를 푼다. joint 모형은 b를 N에 추가하여 크기에 제한 없는 nuisance로 제거한다. 후자는 반경 밖 leakage에 강할 수 있지만 signal과 nuisance를 분리하는 데 필요한 정보가 줄어 variance 비용이 생긴다.

Anchor 설계는 100개 후보 중 20개 label을 선택한다. 이 20개 안에 zero witness 네 개가 포함된다. uniform, 정보량 기준, task metric 기준은 같은 label 수를 사용한다. 실제 영상 연결 실험의 task metric은 rpy의 관측 기하와 정규화한 PnP Jacobian에서 얻으며 reference pose를 사용하지 않는다. Candidate noise는 비교 방법 간 같은 난수를 위해 미리 생성하지만 각 fit에는 선택한 20개 label만 넣는다. 실제 영상 연결 실험에서는 기존 weak label 192개와 covariance 보정 예산을 모든 방법에서 공유했다. 통제 설계의 weak observation은 24개 group의 세 변형, 합계 72개다.

실제 영상 연결 실험에서도 weak·anchor 학습 label과 반복 분산 calibration은 알려진 coefficient, reference offset, leakage와 noise 모형으로 통제 생성했다. 실제 TUM 영상의 기하에 연결한 실험이지만, 자연 reference 오차를 실측하여 그 구조나 covariance를 학습한 결과는 아니다. 추가 pixel bias뿐 아니라 학습 label의 출처도 이 범위에 한정된다.

### 6.3 통제 실험 결과

아래 손실은 실제 자세 RMSE가 아닌 coefficient와 task metric의 proxy다. 독립 생성 설계 48개에서 평균을 계산했다. 단위 없는 proxy의 절댓값을 A·B나 실제 PnP 결과와 직접 비교하지 않는다.

| 참조 오차 조건 | 기존 robust | Zero-unbiased robust | Zero-offset contrast | Zero-offset robust | Zero-offset joint | 정보량 anchor | Task anchor |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Leakage 없음 | 0.2466 | 0.1332 | 0.0419 | 0.2168 | 0.2725 | 0.1820 | 0.2049 |
| 반경 안 leakage | 0.2862 | 0.1296 | 1.8403 | 0.2518 | 0.2725 | 0.2026 | 0.2310 |
| 반경 밖 leakage | 0.4849 | 0.1406 | 12.8903 | 0.4345 | 0.2725 | 0.3002 | 0.3377 |
| Anchor 공통 offset | 1.6263 | 9.4830 | 1.8403 | 0.2518 | 0.2725 | 0.2026 | 0.2310 |
| Loading 오지정 | 1.1160 | 0.9360 | 2.6259 | 1.0796 | 1.1272 | 0.9966 | 1.0492 |

근거는 `results/v2_c/controlled_results.csv`와 `controlled_summary.json`이다. Zero-unbiased는 anchor가 공통 편향 없이 제공된다고 가정한다. 실제로 공통 offset을 넣으면 이 강한 가정 때문에 9.4830으로 악화됐다. Zero-offset은 이를 nuisance로 분리해 같은 조건에서 0.2518을 유지했다.

Joint는 반경 밖 leakage에서 robust보다 낮은 손실을 보였지만, leakage가 없을 때 contrast의 0.0419보다 큰 0.2725를 지불했다. 주어진 B와 다른 loading 오차에서는 joint도 1.1272로 악화됐다. 크기에 대한 robust와 방향 모형 자체가 잘못된 상황의 robust를 혼동하면 안 된다.

Task-aware anchor가 단순 정보량 anchor보다 일관되게 좋지는 않았다. 알려진 metric을 optimizer에 넣었다는 사실만으로 실제 downstream 우위를 얻은 것은 아니다. 같은 설계의 기존 robust와 zero-offset robust는 slope가 같으므로, 두 방법 사이의 이 proxy 감소는 전부 절편 항 제거의 효과다. 이 원인을 새로운 slope 학습 성능과 분리했다.

### 6.4 새 실제 영상 결과와 선택 정책

먼저 개발 rpy의 64개 pair에서 모든 후보에 같은 pose reference 평가 예산을 제공해 alpha를 선택했다. 기존 global alpha 후보군에서는 legacy contrast의 alpha 1이 선택됐고 floor·360의 경험적 guard를 통과했다.

이후 알려진 k=0에서는 무보정을 적용하는 조건을 모든 후보에 동일하게 추가한 별도 정책군을 만들었다. 이 수정은 개발 결과를 본 뒤 등록했지만, 새 시험 결과 파일이 하나도 완성되기 전에 등록했다. 기존 global 정책군을 버리지 않았다. 새 정책군에서는 zero-offset robust의 alpha 1이 선택됐으며 floor·360를 통과했다. 두 정책 모두 그대로 고정하고 새 시험을 실행했다.

k=1에서의 상대 위치 RMSE, mm는 다음과 같다. Label seed와 세 요청 RNG 설정의 반복을 집계한 기술적 수치다. 세 요청 RNG 설정이 실제 독립 sampling이 아니었다는 정정은 다음 절에 설명한다.

| 방법 | desk2 | room | plant |
| --- | --- | --- | --- |
| 무보정 | 17.6573 | 16.7739 | 16.0298 |
| 기존 contrast, global 선택 | 16.9959 | 16.7062 | 17.5188 |
| 기존 robust | 16.9395 | 16.4911 | 16.4590 |
| Zero-offset contrast | 17.0192 | 16.8111 | 17.6852 |
| Zero-offset robust, gate 선택 | 16.7619 | 16.9207 | 17.1758 |
| Joint | 16.8396 | 16.6921 | 17.4787 |
| Uniform anchor | 16.7717 | 16.5151 | 17.5660 |
| 정보량 anchor | 16.7612 | 16.8106 | 17.4445 |
| Task anchor | 16.8647 | 16.4678 | 17.4769 |
| 추가 성분을 정확히 제거한 oracle | 16.5905 | 16.8420 | 17.4066 |

최종 zero gate는 desk2에서는 위치와 weighted pose loss를 개선했지만 room·plant에서는 weighted loss가 악화됐다. 회전 오차만 보면 세 기록 모두 개선되는 반면 위치 오차는 두 기록에서 악화되어 지표 사이의 교환도 있었다. 아래 loss 차이는 gate에서 무보정을 뺀 값이므로 음수가 개선이다.

| 기록 | 무보정 회전 RMSE 도 | Gate 회전 RMSE 도 | 평균 bounded loss 차이 | 손상 비율 |
| --- | --- | --- | --- | --- |
| desk2 | 1.0540 | 0.9383 | -0.00003766 | 32.58% |
| room | 0.7343 | 0.6907 | +0.00000305 | 33.31% |
| plant | 0.6371 | 0.5182 | +0.00003387 | 44.02% |

k=1 전체 pair를 모은 위치 RMSE는 무보정 16.8004 mm, 기존 robust 16.6191 mm, gate 16.9611 mm였다. 반면 기록을 같은 비중으로 계산한 bounded loss는 무보정 0.0018686463, gate 0.0018684013으로 거의 같았다. 단일 집계값의 아주 작은 순위 차이를 안정적인 downstream 우위로 해석할 수 없다.

모든 방법의 새 시험 PnP 실패는 0이었다. desk2에는 reference가 없는 원본 pair 하나가 있어 방법·조건마다 15개 반복 행에 loss 1이 들어간다. 이 공통 항 때문에 desk2의 bounded loss 절댓값이 지배되므로, 상대 감소율만 강조하지 않고 유효 reference RMSE·절대 paired 차이·coverage를 함께 보고했다.

추가 성분을 정확히 제거한 oracle도 plant의 위치 RMSE를 16.0298 mm에서 17.4066 mm로 악화시켰다. 정확한 추가 성분 제거가 전체 자세 metric 개선을 보장하지 않는 실제 사례다. 자연 오차와의 우연한 상쇄, 기하 조건, inlier 선택 및 초기화 등이 가능하지만 이 결과만으로 어느 원인이 지배적인지 단정하지 않는다.

k=0에서의 상대 위치 RMSE, mm는 다음과 같다.

| 기록 | 무보정 | Global contrast | 기존 robust | Zero gate |
| --- | --- | --- | --- | --- |
| desk2 | 16.5905 | 16.8384 | 16.7585 | 16.5905 |
| room | 16.8420 | 16.2182 | 16.8178 | 16.8420 |
| plant | 17.4066 | 17.3799 | 17.3138 | 17.4066 |

Zero gate와 zero-boundary 계열은 무보정과 입력 pixel 및 PnP 출력이 정확히 같았다. 이 성질은 실제로 검증됐다. 기존 절편을 가진 모델은 정상 입력을 바꾸어 desk2에서는 악화하고 일부 다른 기록에서는 자연 오차를 우연히 줄이기도 했다. 정상 입력 비개입 성질과 모든 자세 오차에서의 절대 우월성은 구별해야 한다.

기존 desk를 이용한 고정 inlier 진단도 수행했다. 기존 robust의 pixel MSE는 0.009914로 contrast의 0.146826보다 작았으나, ordinary PnP 위치 RMSE는 robust 16.51512 mm, contrast 16.41805 mm로 반대 순위였다. 같은 mask와 초기값을 고정한 LM에서는 robust 16.37327 mm, contrast 16.39087 mm로 순위가 바뀌었다. 선택·초기화 경로가 proxy에서 pose로 이어지는 관계에 영향을 준다는 진단이며, 순수한 전역 RNG 효과나 최종 시스템 성능을 대신하는 실험은 아니다.

근거는 `results/v2_c/real_summary_corrected.json`, `boundary_summary.json`, `analysis_summary.json`, `real_historical_diagnostic.csv`다. 정상 입력 보존은 유지할 수 있는 결과지만, 주입 오염이 있는 조건의 일관된 우위는 확인하지 못했다.

### 6.5 난수 반복의 실제 유효성

원래 실험은 `cv2.setRNGSeed`에 세 값을 넣어 RANSAC 변동을 확인하려 했다. 그러나 desk2의 23,430개 method·label seed·pair·k 그룹에서 세 설정 사이 pose와 inlier 출력이 달라진 경우는 0이었다. 공식 OpenCV 4.13.0의 [solvepnp.cpp](https://github.com/opencv/opencv/blob/4.13.0/modules/calib3d/src/solvepnp.cpp)에서 사용하는 legacy 경로를 따라가면 [ptsetreg.cpp](https://github.com/opencv/opencv/blob/4.13.0/modules/calib3d/src/ptsetreg.cpp)의 RANSAC run이 매번 같은 지역 RNG를 만든다. 이 경로의 sampling은 전역 seed 설정으로 바뀌지 않는다.

따라서 원래 protocol에 의도했던 독립 RANSAC 반복이라는 표현은 실현되지 않았다. 원시 세 설정은 보존하되, 실제로 독립인 세 번의 sampling으로 계산하지 않는다. 이를 확인하지 않은 채 반복 수만 늘려 오차 막대를 좁혔다면 잘못된 결론이 됐을 것이다.

같은 이유로 초기 v1에서 label seed와 전역 RNG 설정을 함께 바꾼 것을 곧바로 두 난수 원인의 혼재라고 단정할 수 없다. 이 backend에서는 후자의 sampling 난수가 바뀌지 않았다. 보정 pixel이 바뀌어 같은 index sampling 이후의 inlier와 가설 선택이 달라지는 현상은 별도로 남는다.

새 primary와 boundary 전체를 감사해도 96,740개 그룹에서 세 전역 RNG 요청 사이 저장된 pose·inlier 출력 변화는 0이었다. 원본 protocol과 summary는 보존하고 `real_summary_corrected.json`과 `rng_control_audit.json`에 유효 sampling 반복 수가 1임을 정정했다.

이를 보완하기 위해 모델·계수·alpha를 바꾸지 않은 별도 사후 진단을 실행했다. 각 기록에서 결과와 무관하게 균등한 위치의 24개 pair를 고르고, 동일 pair에 세 외부 permutation을 모든 방법·label seed에 공통으로 적용했다. 먼저 reference 오차를 사용하지 않는 12개 probe에서 실제 pose 또는 원래 좌표로 되돌린 inlier mask가 바뀌는지 확인했다. 세 전역 RNG 요청은 12/12에서 같았고 외부 permutation은 12/12에서 달랐다.

전체 진단은 72개 원본 pair, label seed 5개, 외부 순서 3개, k 두 조건, 방법 6개의 12,960행이다. 4,320개 method·label·pair·k 그룹 모두에서 순서에 따라 pose와 inlier mask가 달라졌다. 이 숫자는 독립 환경 수가 아니다.

부분 구간 선택과 sampling 변화를 혼동하지 않도록 원래 순서의 같은 24개 pair와 비교했다. 아래는 k=1 위치 RMSE, mm다.

| 기록 | 원래 순서 contrast | 원래 순서 robust | 순서 변경 contrast | 순서 변경 robust |
| --- | --- | --- | --- | --- |
| desk2 | 16.9082 | 16.7327 | 18.1057 | 18.2309 |
| room | 15.3473 | 15.2812 | 15.2774 | 15.9869 |
| plant | 12.4331 | 12.1328 | 12.1462 | 11.7608 |

Desk2와 room에서는 zero robust와 zero contrast의 위치 RMSE 순위가 바뀌었다. 원래 순서에서의 작은 우위가 다른 sampling 대상 순서에도 안정적으로 유지된다고 주장할 수 없다. 이 진단은 문제를 발견한 뒤 수행한 사후 민감도 검사로, primary 결과와 합치거나 새로운 blind test·새 환경 검증으로 세지 않는다. 입력 순서의 수치 효과와 sampling 대상 변화를 함께 포함하므로 순수한 전역 RNG 분산으로 부르지도 않는다. 근거는 `permutation_summary.json`과 `permutation_same_subset_comparison.json`이다.

### 6.6 수치 수정의 근거

기존 `c_correction.py`는 단위가 매우 다른 signal이나 nuisance 열에서 작은 방향을 수치적으로 버릴 수 있었다. signal·nuisance를 whitening과 SVD/rank 판정 전에 열별로 정규화하고, target 변환을 일관되게 적용했다. 작은 target 행이 상대 허용오차 아래에서 사라지는 반례도 수정했다.

저장된 기존 다섯 모델의 K는 최대 약 2.82e-14 범위에서 보존됐다. 작은 signal, 불균일한 signal 단위, 불균일한 nuisance 단위, 작은 target 행의 네 반례에서는 기존 API의 잘못된 실패 또는 잘못된 식별 판단을 바로잡았다. 이 수정은 실제 반례에 대응한 수치 안정성 수정이며, 새로운 통계적 보장이나 새로운 데이터 성능 실험으로 세지 않는다. 원래 결과와 반례의 전후 출력은 `numerical_regression_audit.json`에 함께 보존했다.

## 7. 연구의 참신성을 어디에 둘 것인가

이번 구현으로 더 강해진 것은 주장과 검증 대상의 일치다. 다만 아래 구성 각각은 선행연구와 이미 널리 쓰이는 방법을 포함한다. 선행연구와의 차이는 한 구성 요소를 붙였다는 사실보다, reference 오차와 개입 의존성을 포함했을 때 무엇을 식별하고 어떤 위험을 실제로 제어하는지에 두어야 한다.

| 방향 | 이번에 확보한 기여 후보 | 현재 증거로 부족한 주장 | 다음 논문의 핵심 검증 조건 |
| --- | --- | --- | --- |
| A | cap 이후 실제 행동을 대상으로 한 하한, 기하와 공유 오차를 보존한 후보 비교 | full 행렬 자체의 실영상 우월성, true pose의 조건부 안전 | 같은 정보·비용에서 단순 회귀보다 남는 이득, 실제 reference 오차 모형 |
| B | 같은 continuation과 예산에서 장기 paired 효과를 만들고 whole-policy로 검증 | 반복 학습의 단조 개선, history 모델의 우월성, 실시간 처리 개선 | 실제 request·acceptance·completion·reflection을 기록한 backend와 강한 고정 정책 대비 이득 |
| C | 정상 입력 경계와 anchor offset 식별성, leakage 모형 실패를 드러내는 평가 | 재매개화를 새 학습 알고리즘으로 설명, pixel MSE 개선을 자세 우위로 대체 | 자연 오염에서 관측 가능한 조건과 실제 PnP·궤적 개선의 연결 |

[IV-SLAM](https://proceedings.mlr.press/v155/rabiee21a.html)은 context에 따른 reprojection error 모형과 이를 이용한 feature 선택·추정을 이미 다룬다. 따라서 A의 차별점을 context 사용 자체에 두기는 어렵다. 최종 관측 의존 행동과 참조 불확실성을 어떻게 검증하는지가 더 구체적인 연구 질문이다.

[Reinforcement Learning Meets Visual Odometry](https://rpg.ifi.uzh.ch/docs/ECCV24_Messikommer.pdf)는 keyframe 및 grid-size 선택을 VO 안의 순차 의사결정으로 다룬다. 따라서 B에서 learned keyframe 선택 자체를 새로움으로 주장하기 어렵다. 상태 복제에 의한 paired 효과, 실제 시스템에서의 지연·반영, 전체 정책을 기준으로 한 위험 검증이 차별화될 수 있는 대상이다. 현재 pilot은 이 중 실제 비동기 부분까지 검증하지 않았다.

[Learn then Test](https://arxiv.org/abs/2110.01052)는 예측 모델을 학습한 뒤 다중 검정으로 위험을 제어하는 일반 틀을 제시한다. A·B의 후보 선택에 사용한 유한 후보 검증 자체를 새 일반 이론으로 포장하지 않는다. SLAM의 상관된 경로, 참조 오차, 관측 의존 보정과 지연된 정책 효과에 맞는 관측 가능한 위험을 만드는 데 남은 문제가 있다.

[Learning To Find Good Models in RANSAC](https://openaccess.thecvf.com/content/CVPR2022/html/Barath_Learning_To_Find_Good_Models_in_RANSAC_CVPR_2022_paper.html)은 단순한 consensus 크기가 자세 품질을 충분히 설명하지 않는다는 점을 다룬다. 이는 C에서 pixel 또는 inlier proxy만으로 자세 개선을 결론짓지 않아야 하는 이유와 관련된다. 해당 논문의 수치를 이 pilot의 성능으로 옮기거나 구현을 재현했다고 주장하지 않는다.

이 비교는 구체적인 선행 구성과의 경계를 확인한 것이며, 최신 전체 문헌에 대한 체계적인 신규성 조사나 최초성 인증은 아니다. 현재 단계의 연구 판단은 증거가 있는 기여 후보를 좁히는 데 둔다.

## 8. 검증, 실행 중 수정과 재현 범위

검증 결과는 다음과 같다. 각 숫자는 검사 항목 수이며, 서로 다른 로봇 실험이나 독립 환경의 수가 아니다.

| 검증 | 결과 | 확인한 대상 |
| --- | ---: | --- |
| 전체 계약 테스트 | 89개 통과 | 기존 및 새 A·B·C 알고리즘, 기하, 정책 계약과 반례 |
| 입력·원본 무결성 | 89/89 통과 | 원본 111파일, 기록 분할, feature와 geometry hash, 모든 pair와 실패 행 |
| 초기 결과 독립 재집계 | 539개 통과 | v1 저장 결과의 수치와 분모. 별도 사본에서 실행하여 원본 결과 유지 |
| 새 결과 독립 재집계 | 32/32 통과 | 선택된 후보의 동일성, 전체 행, 비용 상한, frame에서 시간 복원, raw CSV와 summary |
| C 추가 무결성 | 66/66 통과 | 두 동결 정책, source·계수 hash, 영점 성질, permutation 계약 |
| A 개발 격자 재현 | 42개 격자, 5개 family 선택 일치 | 고정 가중치 재생에서 원래 선택과 점수 차이 0 |

C의 새 primary·boundary 결과는 290,220개 개념적 평가 행을 보존했고, 정상 입력 exact identity 82,920건을 확인했다. 별도 permutation 진단 12,960행도 보존했다. 동일 결과를 재사용한 행과 독립 데이터·실제 계산 호출을 구분한다. 전체 테스트를 실행한 뒤 핵심 모듈과 테스트 소스의 hash가 바뀌지 않았는지도 확인했다. pytest의 경고 한 개는 외부 anyio plugin의 미래 API 변경 경고이며 테스트 실패는 없었다.

실행 중에는 다음과 같은 수정을 했고, 수정 전 자료를 함께 남겼다.

1. A의 PSD·trace projection에서 반복 bisection을 같은 piecewise-linear projection으로 계산하도록 별도 wrapper를 만들었다. 기존 `a_recovery.py`는 유지했다. 독립 worker에서 Q·increment·FW gap의 동등성을 확인한 뒤 calibration과 test를 병렬화했다. 직렬 실행 중 일부 개발 grid가 메모리에만 남아 있었으므로, 원래 candidate checkpoint를 보존하고 동결 가중치로 42개 grid를 다시 계산했다. 후보와 선택 hash는 그대로였다. Protocol의 동률 설명은 실제 raw_key 사전순 comparator와 달랐지만 각 family에 정확한 score 동률이 없어 선택에는 영향이 없었다. 원래 source와 protocol 및 정정 기록을 보존했다.
2. B 실행은 새 시험 단계에서 exit 137로 중단됐다. 메모리 압박은 가능한 원인으로 기록했으며 확정하지 않았다. 동결 weights·정책·gate를 읽고 한 기록씩 처리하며 즉시 저장·해제하는 경로로 재개했다. 개발 점수와 calibration 이득의 재생 차이는 모두 0, hash 변화와 예산 위반은 0이었다. 현재 재현 driver에도 같은 메모리 처리 구조를 반영했고 기존 결과를 새 fit으로 덮어쓰지 않도록 했다.
3. C의 전역 RNG 설정이 실제 legacy sampler에 전달되지 않는 문제를 공식 source와 출력으로 확인했다. 원본 실험을 보존하고 정정 summary를 추가했다. 실제 출력 변동이 발생하는 외부 permutation 진단을 별도로 실행했으며, 새로운 정책 선택이나 재학습에는 사용하지 않았다.
4. C의 signal·nuisance·target 단위 문제는 실제 반례로 확인하고 수정했다. 기존 다섯 모델과의 수치적 일치, 제약, 영점 출력을 검사했다. 수정 전 네 반례 출력도 함께 보존했다.

원본 111개 경로 중 v2 작업본에서 바뀐 기존 파일은 README, 데이터 출처 문서, `c_correction.py` 세 개였다. 기존 결과 파일은 하나도 바뀌지 않았다. 추가 구현과 모든 새 결과는 별도 v2 경로에 있다. 기록은 `results/v2_change_scope.json`에 있다.

계산량도 모델의 성과와 구별했다. C의 PnP/LM 평가 backend 호출은 primary 162,347회, boundary 추가 17,535회, permutation과 probe 8,064회, task metric 구성 32회로, 나열한 범위에서 합계 187,978회였다. 이는 조기 실패 반환을 포함한 backend 호출 카운터이며 native OpenCV 함수가 실행된 횟수와 같지 않다. 대응점이 8개보다 적어 조기 반환한 경우가 primary calibration 72회, boundary 추가 calibration 30회 포함된다. Feature 추출과 provenance·unit test 재검사는 이 카운터 밖이다. Primary 경과시간은 약 2,618.7초, permutation은 약 264.5초였다. 동일 입력 재사용과 여러 worker는 실험 실행을 위한 방식이며 배포 속도 우위의 근거가 아니다.

B는 각 정책에서 새 시험 691 frame의 registration을 요청했다. 모든 14개 정책의 기록별 고유 registration pair 합집합은 855 / 1,137 / 944개였다. 이는 행동 로그에서 복원한 값으로 cache miss나 CPU 시간 실측을 뜻하지 않는다. A의 최종 none 어댑터는 Q를 계산하지 않지만 그 전에 필요한 영상·매칭·기하 비용은 남는다.

근거는 `results/v2_test_suite.txt`, `v2_integrity.json`, `v2_original_validation.json`, `v2_independent_audit.json`과 방향별 감사·정정·실행 기록이다.

최종 교차검토에서는 수치를 바꾸지 않고 범위 설명 여섯 곳을 보완했다. 통제 생성기의 보조 정보, 전체 대응점 PnP의 cap 차이, B의 첫 개입 비용 차감, C의 학습 label 출처, 모든 k에서의 절편 제거, backend 호출 카운터의 범위를 명확히 했다. 검토 전 전체 초안은 `notes/SLAM_ABC_v2_Analysis_Before_Review_KO.md`, 수정 전 표현과 이유는 `notes/v2_report_review_changes.md`에 보존했다.

원시 frame와 pose가 같아도 library 버전, CPU 수치와 RANSAC 구현에 따라 마지막 자리나 경계 사례가 달라질 수 있다. 제공된 feature cache에서 시작하는 재현과 원본 PNG에서 특징을 다시 추출하는 재현을 구별한다. 모든 반복 seed와 후보 선택 기록을 남겼지만, 이것이 다른 로봇·조명·동적 환경에 대한 일반화를 보장하지는 않는다.

## 9. 이후 진행 우선순위

현재 선택된 정책은 이 pilot의 동결된 결과다. 이를 곧바로 실제 로봇 배포 권고로 옮기지 않는다. A는 무보정, B의 gate는 risk rule, C의 보충 정책은 알려진 k=0에서 무보정하는 zero-offset robust였다. B의 fallback 자체나 C의 k>0 성능에는 새로운 안전 보장이 붙지 않았다.

다음 발전의 우선순위는 다음과 같이 정리된다.

| 우선순위 | 유지할 성과 | 다음으로 필요한 증거 | 진행 기준 |
| --- | --- | --- | --- |
| 공통 1 | 고정 분할·실패 분모·원시 결과·동결 정책 | 독립적인 학습·calibration 기록 확대, reference 오차와 검증력 설계 | 실제로 통과 가능한 위험 기준을 사전에 계산하고 다른 환경에서 평가 |
| A | 최종 행동 하한과 기하·전체 잔차 비교 | 동일 정보·비용에서 단순 회귀보다 남는 이득, 기권의 손상 회피와 기회손실 | 여러 기록에서 개선·tail·비용이 함께 유리할 때 복잡한 Q 구조 확대 |
| B | 정책 일치 paired rollout과 전체 시간 지표 | 다양한 기록의 상태·개입 label, 실제 반영 지연·실현 비용 계측 | 강한 fixed 정책 대비 기록별 이득과 실패가 함께 개선될 때 native 제어 확장 |
| C | 정상 입력 비개입, anchor offset·식별성 검사 | 자연 오염에서 관측 가능한 조건, 모형 오지정, downstream·sampling 안정성 | 단순 contrast와 실제 자세 지표를 기준으로 이득이 재현될 때 joint/task 설계 확대 |

B에서 쓴 Hoeffding 범위와 후보 수를 유지한다면, 감산항을 normalized gain 0.1 미만으로 만드는 데만 1,016개, 0.2 미만에는 254개의 독립 calibration 경로가 필요하다. 이는 학습 성능의 목표치나 실제 환경의 독립성을 자동 확보하는 수가 아니다. 현재 16개·2개 자료에서 기준만 느슨하게 바꾸어 양의 인증을 얻는 방식은 채택하지 않았다. 더 효율적인 경계를 쓸 때도 독립 단위, 후보 고정, reference 가정과 사전 선택을 먼저 정당화해야 한다.

A의 전체 z 회귀와 기하 조건화는 통제 생성기에서 유효한 비교 기준이 됐지만, 실제 영상에서는 pooled 학습과 변화하는 기하의 간극이 남았다. B는 긴 label과 복잡한 입력을 만드는 것만으로 부족했고, 관측 상태·실제 비용·정책 유도 상태 변화에 대한 더 많은 자료가 필요했다. C는 복잡한 robust 구조보다 먼저, 무엇이 식별되고 어떤 경계 조건을 실제로 아는지 명시하는 것이 중요했다.

현재 증거에 맞는 연구 주제는 ‘더 복잡한 SLAM 보정기’의 우월성보다, reference가 불완전하고 개입이 이후 데이터를 바꾸는 상황에서 어떤 수정의 이득을 식별하고 검증할 수 있는가다. 이번 구현은 이 질문을 검증할 수 있는 재현 기반과 실패 사례를 확보했다. 이를 넘어서는 전체 시스템 성능 주장은 다음 독립 실험의 과제로 남긴다.

## 10. 증거 안내

| 확인할 내용 | 패키지의 파일 |
| --- | --- |
| 초기 결과와 수정되지 않은 원본 | `baseline/SLAM_ABC_v1_Original.zip`, `REPORT_KO.md` |
| 공통 실험 분할과 native 이식 조건 | `protocol_v2.json` |
| 실제 영상의 선택 frame와 archive identity | `data_v2/{recording}/subset_manifest.json` |
| A 기하 조건과 최종 행동 검증 | `results/v2_a/METHOD.md`, `synthetic_summary.json`, `rgbd/summary.json` |
| B horizon, 반복 정책과 실제 비용 | `results/v2_b/IMPLEMENTATION.md`, `synthetic/summary.json`, `rgbd/summary.json` |
| C 식별성·통제 결과·두 정책군 | `results/v2_c/saved_design_audit.json`, `controlled_summary.json`, `real_summary.json`, `boundary_summary.json` |
| 결과의 독립 재집계 | `results/v2_independent_audit.json` |
| 자료 무결성 | `results/v2_integrity.json`, `REPLAY_MANIFEST.json`, `MANIFEST_V2.json` |
| 설치와 실행 명령 | `README.md`, `requirements-dev.txt` |

최종 구현·결과 ZIP에는 `slam_reliability_v2` 아래의 replay 입력도 함께 들어 있다. 별도 자료 ZIP을 합칠 필요 없이 제공한 feature 입력에서 재실행할 수 있다. 원본 RGB·depth PNG, TUM TGZ, 외부 Python 배포물은 포함하지 않는다. Feature cache와 기하 입력, 원시 결과 및 동결 모형은 재현 가능하도록 제공한다.
