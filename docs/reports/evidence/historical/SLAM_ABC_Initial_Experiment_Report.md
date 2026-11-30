# SLAM A B C 구현과 초기 실험 보고서

2026년 11월 24일, America/New_York 기준

## 1 완료 결과와 현재 판단

A의 강건 행렬 복원, B의 반복 개입 정책, C의 참조 오차를 분리하는 보정을 각각 구현하고, 통제 실험과 실제 TUM RGB-D 영상의 초기 기하 실험을 실행했다. 코드, 고정된 실험 설정, 학습 모델, 전체 결과 CSV, 원시 배열, 실행 기록과 회귀 테스트를 함께 제공한다.

현재 증거는 세 방향의 구현 가능성과 필요한 연구 수정을 구체화한다. A는 통제 조건에서 유해한 복원을 억제했지만 실제 영상의 경험적 불확실성 반경에서는 전부 기권했다. B는 시험 영상에서 기본 키프레임 정책보다 정확도 기준을 만족한 시간을 늘렸지만 강한 휴리스틱과의 차이는 작다. C는 주입한 관측 오차를 크게 줄였으나 contrast GLS보다 더 좋은 자세 추정으로 이어지지는 않았다.

완료한 구현은 핵심 알고리즘과 초기 연구용 backend다. ORB-SLAM3의 native 지도 갱신, BA, 루프 폐쇄, 비동기 스케줄러에 이식한 시스템은 아니다. 기존 연구의 전체 신경망이나 실제 로봇을 재현한 결과로 해석하지 않는다. 이 범위를 전제로 초기 구현과 실험은 완료됐다.

### 구현 범위

| 방향 | 실행한 핵심 구현 | 실제 영상 연결 | 아직 검증하지 않은 주장 |
| --- | --- | --- | --- |
| A | raw 교차 모멘트, PSD contraction, trace 제약, 강건 기대 이득 하한, 최소 trace 축소 | 고정 ROI에서 제외한 대응점의 grouped residual을 이용한 상대 자세 복원 | 학습된 의미 분할의 효과, 지도 품질, 전체 SLAM의 조건부 개선 보장 |
| B | 유한 종료시각, 정책별 continuation, 상태 복제, 지연·거절·취소·단일 pending, 직접 가치·occupancy 비교 | 실제 키프레임 교체와 동일 미래 영상의 두 분기 실행 | 실제 비동기 지연 개선, 복잡한 상태 모델의 우위, 반복 배포의 단조 개선 |
| C | exact nuisance contrast, 식별성, covariance-aware GLS, 제한된 선형 클래스의 minimax solver | 실제 대응점에 주입한 pixel bias를 보정한 뒤 PnP 평가 | 자연 오염에 대한 학습, reference 구조의 실제 유효성, 궤적 정확도 우위 |

수치 최적화의 gap, 통계적 불확실성 집합의 타당성, downstream 자세 성능은 서로 다른 검증 항목이다. 하나의 성공으로 나머지가 성립한다고 해석하지 않는다.

## 2 데이터와 평가 계약

### 통제 실험의 독립 단위

| 방향 | 학습 | 보정 | 시험 | 반복과 원시 결과 |
| --- | --- | --- | --- | --- |
| A | 960 original routes | 720 routes | 960 routes | 3 seeds, 4 regimes, route당 24 frames. 시험 960 routes × reference 3수준 × 9방법 = 25,920행 |
| B | 96 original routes | 36 routes | 기본 시험 72, shift 36 routes | 3 seeds. 4,498 paired checkpoints, 9정책 × 108 평가 routes = 972행 |
| C | 80 original routes와 40 anchor 식별자 | 200 routes | 80 routes | 5개 fitted-design seed clusters. 20개 학습 잡음 반복 × 4조건 × 8방법을 포함해 51,200행 |

위 original route는 통제 생성기의 원래 경로 단위다. 실제 촬영한 환경 수와 다르다. 같은 경로에서 만든 corruption variant, reference 수준, checkpoint, 학습 잡음 반복을 새로운 독립 환경으로 세지 않았다. A와 B의 구간은 고정한 학습 모델 아래 시험 경로를 resample한 기술적 구간이며, C의 구간은 다섯 seed cluster를 resample한다. 전체 학습 과정과 모든 새로운 환경의 불확실성을 포괄하지 않는다.

### 실제 RGB-D 영상

공식 TUM 자료에서 RGB를 세 프레임마다 하나씩 최대 240개 선택하고, 가장 가까운 depth를 20 ms 이내에서 연결했다. 원본 파일의 URL·SHA-256·선택 프레임은 provenance 폴더에 있다. 이 SHA-256은 내려받은 내용의 식별값이며, 공식 체크섬과 독립 대조한 인증값은 아니다.

| 역할 | 원래 기록 | 선택 RGB-D frames | 첫 프레임부터 마지막 프레임까지 |
| --- | --- | ---: | ---: |
| 학습 | freiburg1_xyz | 240 | 23.9041초 |
| 보정 | freiburg1_rpy | 240 | 23.9010초 |
| 고정 시험 | freiburg1_desk | 199 | 19.8044초 |

세 방향이 동일한 원래 sequence 분할을 공유한다. 시험은 desk 한 경로이므로 frame 수나 seed 수를 이용한 환경 일반화 신뢰구간을 제시하지 않는다. 이 desk 결과에 맞춰 모델·반경·임계값을 다시 선택하지 않았다.

깊이는 PNG 값/5000 m로 변환했다. 등록된 depth에 대한 공식 권고에 따라 ROS 기본 intrinsic인 fx=fy=525, cx=319.5, cy=239.5를 사용했고, 이미 반영된 depth scaling을 다시 적용하지 않았다. 참조 자세는 translation 선형 보간과 rotation SLERP로 RGB 시각에 맞췄다. 관련 근거는 [TUM 파일 형식](https://cvg.cit.tum.de/data/datasets/rgbd-dataset/file_formats)이다.

실제 backend는 ORB 특징, Hamming 매칭, source depth의 3D 점, PnP-RANSAC와 LM refinement를 사용한다. OpenCV PnP가 주는 reference-to-camera 변환을 역변환해 camera-to-reference 자세로 사용한다. 이 관례는 [OpenCV 공식 PnP 문서](https://docs.opencv.org/4.13.0/d5/d1f/calib3d_solvePnP.html)와 geometry 계약 테스트로 확인했다.

A와 C는 인접 프레임 쌍의 상대 자세를 평가한다. B는 처음의 공통 좌표계에서 누적되는 온라인 추적을 평가한다. 이 수치는 서로 다른 문제의 지표이므로 같은 RMSE 순위표에 합치지 않는다. B에 정책별 최적 궤적 정렬을 따로 적용하지 않았고, 추적 실패를 전체 평가 시간에서 제거하지 않았다.

## 3 A 강건 행렬 복원

### 구현한 알고리즘

고정한 상태와 gain에서 오차를 \(e_Q=e_0+GQz\)로 표현하고, \(0\preceq Q\preceq I\), \(\mathrm{tr}(Q)\le b\)를 만족하는 복원 행렬을 계산한다. \(C=E[ze_0^\top]\), \(M=E[zz^\top]\)는 평균을 제거하지 않은 raw moment다. 비영 평균과 reference 오차의 상관을 지우지 않는다.

강건 목적은 다음과 같다.

\[
\max_Q\;2\operatorname{tr}[(\widehat A-\epsilon_A I)Q]
-\operatorname{tr}[S Q(\widehat M+\epsilon_M I)Q],
\quad
\widehat A=-\operatorname{sym}(\widehat C W G),
\quad S=G^\top W G.
\]

주어진 불확실성 상계가 실제 조건부 모멘트를 포함할 때 이 식을 이득 하한으로 해석할 수 있다. 구현은 full 및 diagonal projected gradient, scalar-on-pose-subspace, rank-one heuristic을 제공한다. 수치 결과가 유해하면 Q=0을 유지한다. trace는 복원 강도 제약이며 feature 개수나 계산 시간 예산을 뜻하지 않는다.

full Q를 먼저 최적화하고 \(GQ\)를 보존하는 최소 trace 표현을 계산한다. 축소된 변수에서 더 빠르게 풀었다는 성능 주장은 하지 않는다. 자세 갱신은 기준 좌표계 translation과 오른쪽 SO(3) increment를 사용한다. 회전 손실은 등방 가중 geodesic loss이며, 임의의 anisotropic rotation metric이나 후속 BA에 같은 보장이 자동으로 적용되지는 않는다.

### 통제 실험

정확한 reference와 shared-static-noise 조건에서 no-correction 대비 자세 손실 감소율은 다음과 같다. 원자료는 results/a_route_results.csv, 집계는 results/a_summary.json이다.

| 방법 | 자세 손실 감소율 |
| --- | ---: |
| Oracle full | 63.064% |
| 학습 full, 불확실성 벌점 없음 | 62.583% |
| 학습 scalar on pose subspace, 벌점 없음 | 50.873% |
| 학습 diagonal, 벌점 없음 | 50.818% |
| 강건 scalar on pose subspace | 11.086% |
| 강건 diagonal | 16.723% |
| 강건 full | 17.776% |

강건 full은 이 조건에서 개선하지만 강건 diagonal과의 추가 차이는 작다. 불확실성 벌점이 없는 full과의 차이는 정상 조건에서 보수성 비용이 크다는 뜻이다. reference level 0.1에서는 강건 full 개선이 약 1.47%로 줄고, level 1.4에서는 기권한다. 강한 reference 편향과 adverse dynamics가 겹친 조건에서 naive full은 손실을 약 81.81% 늘렸으나 강건 방법은 기권했다. 약한 signal에서도 유용한 작은 개선을 포기하는 결과가 남았다.

알려진 통제 생성기와 대조한 full-robust 모멘트 상계 검사는 36/36, 실제 기대 이득 하한 검사는 36/36 통과했다. 최대 FW gap은 6.18e-10, 최소 trace 축소 후 최대 GQ 차이는 1.80e-16이다. 이는 이 생성기에서 수행한 유한 검사이며 분포에 무관한 조건부 coverage 정리가 아니다.

### 실제 영상 실험

이미지 중앙의 고정 ROI를 일부러 제외한 baseline에서 네 공간 그룹의 residual을 만든다. 이 ROI는 의미 분할이나 동적 물체 탐지 모델이 아니다. 후보 관측에는 0, 3, 9 px 표준편차의 그룹별 Gaussian shift를 주입했다. 같은 프레임 쌍은 오염 크기에 걸쳐 같은 난수 방향을 사용한다. 각 방법은 198개 시험 쌍 모두에서 평가했다.

학습은 xyz의 raw moment, 반경은 rpy와의 모멘트 차이로 고정했다. loss는 position 제곱 오차 + 0.1 × rotation radian 제곱 오차다. 표의 감소율은 같은 제외 baseline 대비다. 원자료는 results/rgbd_a_pair_results.csv다.

| 방법 | 정상 조건 위치 RMSE mm | 0 px 손실 감소 | 3 px 손실 감소 | 9 px 손실 감소 |
| --- | ---: | ---: | ---: | ---: |
| ROI 제외 baseline | 22.968 | 0.000% | 0.000% | 0.000% |
| 모든 대응점 PnP | 16.156 | +49.150% | -82.367% | -337.965% |
| 고정 0.5 복원 | 20.418 | +20.705% | +0.053% | -80.780% |
| 학습 scalar | 22.814 | +1.345% | -0.253% | +0.047% |
| 학습 diagonal | 22.699 | +2.264% | +0.058% | +0.099% |
| 학습 full | 22.651 | +2.656% | -0.487% | -0.321% |
| 강건 full | 22.968 | 0.000% | 0.000% | 0.000% |

음수는 baseline보다 악화됐다는 뜻이다. 세 강건 방법은 모든 시험 쌍에서 기권하여 baseline과 같았다. 정상 조건에서는 단순한 고정 복원과 모든 대응점을 사용하는 PnP가 학습 full보다 좋았다. 오염이 커지면 그 단순한 방법도 악화된다. 현재 결과는 행렬 복원이 실영상에서 scalar 또는 diagonal보다 실질적으로 우월하다는 결론을 지지하지 않는다.

현재 context는 residual 크기의 두 구간뿐이고 frame마다 G가 달라진다. 이를 pooled moment로 학습했으므로 정확한 h와 G에 조건부인 모멘트 가정은 검증되지 않았다. increment cap이 현재 innovation에 의존하는 경우에는 사후 Q를 고정 Q의 기대식에 넣는 것만으로 원래 보장이 성립하지 않는다. 저장한 after-cap gain은 추정 proxy다. 이번 learned 방법에는 실제로 cap이 활성화되지 않았지만 일반 API 해석의 제한은 남는다.

첫 실행에서는 full solver 594회 중 477회가 350회 반복 상한에서 gap 목표 1e-9를 충족하지 못했다. 학습 모델, split, 반경을 그대로 두고 수치 반복 상한만 2,500회로 올렸다. 수정 전 결과는 results/revisions/rgbd_a_350iter에 보존했다. 모델 파일 SHA-256은 수정 전후 동일하다. 최종에도 95/594회가 목표를 넘었고 최대 gap은 1.71386e-8이다. 따라서 완전히 수렴한 exact optimizer의 비교로 표현하지 않는다. 정상 조건 full의 감소율은 2.6576%에서 2.6562%로 거의 바뀌지 않았다.

최종 full solver의 평균 시간은 오염 조건별 약 31, 84, 98 ms다. 이미지 추출·매칭·기하 처리 비용은 제외한 값이고 동시 실행 부하의 영향도 있어 실제 SLAM의 실시간 성능으로 해석하지 않는다. 강건 방법의 빠른 Q=0 종료도 전체 계산 비용이 0이라는 뜻은 아니다.

현재 영상 결과에서 우선 필요한 수정은 더 큰 모델의 도입보다 gain 및 reference 상태를 충분히 표현하는 context, 독립적인 보정 경로 수, 기권률과 유용한 복원 손실을 함께 평가하는 calibration 설계다. 이는 새 시험 경로에서 검증할 후속 가설이며 이번 desk 결과를 다시 최적화한 변경은 적용하지 않았다.

## 4 B 반복 개입 정책

### 구현한 정책 계약

정책 효과를 \(D^\pi=Y^{1\to\pi}-Y^{0\to\pi}\)로 정의해 개입 뒤의 continuation 정책을 명시했다. 두 분기는 전체 상태를 복제하고 같은 외생 입력을 받지만, 이후 행동·queue·지도 반영 상태는 각 분기의 실행 결과에 따라 바뀐다. 종료시각은 같고, 거절·취소·미완료 작업과 소요 시간도 남긴다.

통제 simulator는 12초 경로, 0.1초 입력 간격, 기본 키프레임 작업과 추가 작업, 부하에 따른 service, 반영 지연, cooldown, 단일 pending 추가 요청을 구현한다. 계수는 투명하게 선언한 생성 모델이다. 실제 SLAM에서 측정해 추정한 시스템 모델이 아니다. 관측 residual proxy도 실제 drift와 상관하도록 만든 생성기 변수이므로, 실제 tracker에서 같은 관측성을 확보했는지는 별도 문제다.

native continuation으로 첫 번째 head를 학습하고, 첫 정책으로 다시 방문한 상태에서 정책별 label을 생성해 두 번째 head를 학습했다. 직접 가치 회귀와 18-category occupancy 비교는 같은 학습 쌍을 사용한다. occupancy 모델은 time occupancy 예측이며 완전한 Markov 전이 모델이 아니다.

### 통제 실험 결과

아래는 12초 중 true usable time의 경로 평균이다. 실제 시간 지연까지 포함하는 이 표는 통제 simulator의 결과다. 원자료는 results/b_route_results.csv다.

| 정책 | 기본 시험 72경로 초 | native 대비 초 |
| --- | ---: | ---: |
| Native | 6.817 | 0.000 |
| Always request | 4.769 | -2.047 |
| Risk threshold | 5.799 | -1.018 |
| Delay-aware heuristic | 8.349 | +1.532 |
| Direct pi1 | 8.414 | +1.597 |
| Direct pi2 | 8.482 | +1.665 |
| Joint occupancy pi2 | 8.429 | +1.613 |
| Reference interval pi2 | 8.419 | +1.603 |
| Empirical radius pi2 | 8.414 | +1.597 |

Direct pi2의 native 대비 평균 개선은 1.665초이며 기술적 route-bootstrap 95% 구간은 [1.306, 2.056]초다. 강한 delay-aware heuristic 대비 개선은 0.133초, 구간은 [-0.182, 0.476]초로 우위를 확정할 수 없다. 두 번째 정책 반복의 추가 이득도 구간에 0을 포함하고 occupancy 모델도 직접 회귀보다 좋지 않았다.

Shift 36경로에서는 native 3.486초, delay-aware heuristic 4.828초, direct pi2 4.608초였다. 기본 시험에서의 모델 순위가 바뀐다.

생성기의 알려진 pointwise reference bound에서 모든 저장 paired outcome의 실제 효과가 계산한 구간에 들어갔다. 그러나 direct pi2-minus-native의 reference-only whole-policy 평균 효과 구간은 [-0.840, 3.940]초로 양의 개선을 확정하지 못했다. lower/upper label을 회귀한 예측값에는 원래 label의 결정적 보장이 그대로 이전되지 않는다. 보정 경로를 threshold와 residual radius 선택에 재사용했으므로 독립 fixed-predictor calibration으로 해석하지 않는다. 명목 90% empirical radius의 held-out coverage는 seed별 79.04%, 85.79%, 91.76%였다.

### 실제 키프레임 개입

실제 영상에서는 현재 키프레임을 유지하는 분기와 현재 이미지를 추가 키프레임으로 삼는 분기를 복제해 최대 20개 미래 선택 프레임을 재생했다. native 정책은 두 분기에서 계속 동작하고, 마지막 짧은 구간도 같은 종료 프레임을 사용한다. xyz의 paired label 87개로 직접 가치 회귀를 학습했으며, rpy에서 0.10초 임계값을 선택한 뒤 desk를 평가했다.

추가 키프레임은 이 backend에서 즉시 활성화된다. 실제 비동기 작업 지연을 측정해 처리한 실험이 아니므로 아래 지표는 deadline이 없는 accuracy-qualified duration이다. 각 평가 프레임의 위치 5 cm 및 회전 5도 조건을 앞선 timestamp 구간에 가중했다. 19.8044초 전 구간이 분모이며 실패 구간을 제외하지 않는다. 원자료는 results/rgbd_b_frame_results.csv와 rgbd_b_route_results.csv다.

| 정책 | 정확도 조건 충족 초 | 위치 RMSE m | 회전 RMSE 도 | 추가 키프레임 | 추적 실패 프레임 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Native | 0.699961 | 0.128003 | 5.782894 | 0 | 1 |
| Risk heuristic | 4.199870 | 0.155470 | 6.279738 | 36 | 0 |
| Age-4 heuristic | 1.399951 | 0.123922 | 6.170492 | 44 | 0 |
| Aggressive | 1.400231 | 0.122142 | 7.570997 | 97 | 0 |
| Learned direct value | 4.399988 | 0.117111 | 3.857183 | 40 | 0 |

학습 정책은 native보다 약 3.700초 늘렸고 risk heuristic보다 약 0.200초 늘렸다. 이는 단일 경로에서 관찰한 차이다. 학습 정책의 정확도 조건 충족 비율도 전체 경로의 약 22.2%이므로 실용적 추적 품질이 충분하다는 결론은 아니다. 누적 위치 RMSE는 유효 추정에서 약 11.7 cm다.

학습 경로 xyz에서는 반복 학습 정책이 7.902초로 native의 9.205초보다 나빴다. native-continuation의 단발 20-frame 효과를 반복 정책에 사용하는 한계가 실제 결과에서도 드러난다. Desk의 단발 paired checkpoint 66개 중 정확도 시간 개선은 6개, 악화는 1개, 동일은 59개다. 이 checkpoint들은 서로 겹치는 동일 경로의 구간이다.

A/A 재생은 새로운 registration을 계산해도 자세 entry의 최대 차이 0이고 행동도 같았다. 이는 이 deterministic 작은 backend의 실행 재현성 검사다. 실제 multithreaded SLAM의 비결정성을 검증한 결과는 아니다.

위치 5/10/20 mm와 회전 0.5/1/2도의 reference bound 민감도도 저장했으며, 이 값은 검증된 TUM 상계가 아닌 가정이다. 예를 들어 5 mm와 0.5도 상계 가정에서 learned-minus-risk 효과 구간은 [-1.500, 0.900]초다. Point estimate에서 나타난 작은 우위가 참조 불확실성 아래 보장되지는 않는다.

공통 backend의 경계 처리 수정 뒤 3,316개 서로 다른 registration pair를 검사했다. 정확히 0인 RMSE, 비유한 pose, invalid flag와 반환 pose의 불일치는 실제 사용한 pair에서 모두 없었다. 고정된 모델로 15개 전체 trajectory와 action/validity 및 228개 paired target을 다시 계산한 값은 수정 전과 정확히 같았다. 기록은 results/rgbd_b_backend_audit.json이다.

다음 구현 판단은 강한 휴리스틱을 유지하면서 실제 backend의 request, acceptance, completion, reflection, 실패와 deadline을 계측하는 것이다. 현재 초기 결과만으로 복잡한 neural architecture나 joint dynamics 모델을 확대할 근거는 부족하다.

## 5 C 참조 오차를 분리하는 보정

### 구현한 통계적 대상

학습 관측을 \(y=Hw+N\nu+Bu+\epsilon\)로 표현한다. N의 실제 loading이 정확하고 feature·그룹 선택이 reference 오차에 의존하지 않으면 contrast로 \(N\nu\)를 소거할 수 있다. 이 과정에서 signal 방향도 사라질 수 있으므로 식별 가능성을 먼저 검사하고 절대 방향에 anchor를 넣는다.

구현한 minimax 문제는 \(KH=I,\ KN=0\)인 선형 추정량 클래스에서 다음 위험을 최소화한다.

\[
\operatorname{tr}(M K\overline\Sigma K^\top)
+\rho^2\|M^{1/2}KB\|_{\mathrm{op}}^2.
\]

고정된 설계와 선택에 조건부로 확률 오차의 평균이 0이고 covariance가 입력 상계 이하라는 가정에서 위험식을 해석한다. 확률적 상관은 covariance에, bounded deterministic leakage는 B와 반경에 둔다. 모델링하지 않은 평균 오차까지 covariance 상계로 처리한 것은 아니다. trace 제약을 갖는 PSD dual 변수와 constrained GLS를 결합하고 FW gap과 원래 신호·nuisance 제약을 함께 검사한다. gap은 주어진 목적의 수치 진단이다. 추정한 covariance 상계가 실제 reference 오차를 포괄한다는 증거와 구별한다.

이 최적성은 지정한 signal-preserving linear 클래스 안의 결과다. bounded parameter에서 shrinkage가 더 좋거나, 구조적 오염에서 median 같은 비선형 추정량이 문제를 풀 수 있다는 반례를 테스트에 남겼다. 수정한 관측 MSE가 자세 MSE를 줄이지 않는 반례도 포함했다.

### 통제 실험

아래는 held-out bias prediction MSE다. 5개 seed cluster, reference 네 조건, 8개 방법 중 주요 비교를 보여준다. 원자료는 results/c_route_metrics.csv다.

| 조건 | OLS | Contrast GLS | Anchor only | 강건 선형 |
| --- | ---: | ---: | ---: | ---: |
| Clean reference | 0.00050313 | 0.00646908 | 0.01770987 | 0.01029007 |
| Exact shared offset | 0.19994388 | 0.00646908 | 0.01770987 | 0.01029007 |
| Bounded leakage | 0.22821623 | 0.03933527 | 0.01770987 | 0.01439676 |
| Beyond-bound stress | 0.31053452 | 0.13766943 | 0.01770987 | 0.02713476 |

Bounded leakage에서 강건 추정은 contrast GLS보다 MSE가 약 63.40%, anchor-only보다 약 18.71% 낮다. 정확히 공유되는 오차만 있고 leakage가 없거나 reference가 깨끗한 조건에서는 보수성 비용이 나타난다. 실제 leakage가 선언한 반경의 두 배이면 anchor-only가 더 좋다.

약한 label만으로는 세 계수 중 두 방향만 식별되고 anchor를 추가해야 세 방향이 식별된다. Covariance inflation 1.5는 경험적 설계값이다. 알려진 생성기의 covariance가 상계 안에 들어가는지 다섯 seed에서 확인했지만, 일반적인 coverage 보장은 아니다.

### 실제 대응점과 PnP 실험

xyz의 실제 대응점 64개 그룹에 k=0, 0.5, 1의 변형을 주고 동일 그룹의 reference offset을 공유시켰다. 모든 방법은 동일한 weak label과 20개의 2D vector anchor label을 받는다. feature는 source pixel·source depth와 알려진 오염 강도 k로 만든 고정 affine 설계다. true intercept를 0으로 설정했으므로 k=0에서 주입한 bias는 정확히 0이다.

rpy는 feature metric을 제공하고 독립적으로 생성한 repeated-label noise difference로 covariance를 보정한다. 자연 keypoint 또는 motion-capture reference 오차를 실측해 학습한 covariance는 아니다. 모델을 고정한 뒤 desk의 198개 인접 쌍, label-noise seed 5개, 2조건, 6방법으로 11,880회 PnP를 평가했다. 변형은 매칭 뒤에 주입하므로 feature 재검출과 재대응은 평가 범위에 포함되지 않는다.

원래 검출 pixel은 인위적으로 추가한 성분의 reference다. 자연 영상의 정확한 feature ground truth로 간주하지 않는다. 아래 pixel MSE도 추가 성분을 얼마나 제거했는지 측정한 값이다. 각 쌍에서 두 좌표와 대응점의 제곱 오차를 평균한 뒤 프레임 쌍과 학습 seed에 동일한 가중치로 평균한다. 원자료는 results/rgbd_c_pair_metrics.csv다.

| 방법 | 주입 성분 pixel MSE px² | 상대 위치 RMSE m | 상대 회전 RMSE 도 |
| --- | ---: | ---: | ---: |
| No correction | 7.69437764 | 0.01660215 | 0.965007 |
| Naive noisy-label | 2.27505877 | 0.02154446 | 1.076215 |
| Contrast GLS | 0.14682630 | 0.01641805 | 0.871371 |
| Robust linear | 0.00991437 | 0.01651512 | 0.874174 |
| Anchor-only ridge | 0.54906570 | 0.01797116 | 0.957480 |
| Oracle injected-bias removal | 약 0 | 0.01615619 | 0.864757 |

강건 선형 보정은 contrast GLS보다 pixel MSE를 약 93.25% 낮췄지만, 위치와 회전 RMSE는 contrast GLS보다 약간 높다. Naive noisy-label 방법도 무보정보다 pixel MSE를 약 70.43% 낮추면서 위치 RMSE를 약 29.77% 늘렸다. 이는 실제 image geometry에서 관측 오차와 자세 품질의 목적이 어긋날 수 있음을 보여준다. 공간적 오차 방향, PnP 민감도, RANSAC inlier 변화 중 어떤 요인이 얼마나 기여했는지는 이 실험만으로 분해하지 않았다.

No-injection 조건에서는 강건 보정의 위치 RMSE 0.01645687 m, 회전 RMSE 0.872478도가 무보정의 0.01615619 m, 0.864757도보다 나쁘다. 학습된 intercept에 의한 harm이 남는다. 결과를 본 뒤 기권 threshold나 shrinkage를 선택해 이 값을 개선하지 않았다.

모든 조건·방법에 990개 반복 pair 평가가 있고 pose 실패와 reference 누락은 0이다. 약한 label만으로는 5계수 중 4방향만 식별되며, 20개 vector anchor를 추가하면 모든 seed에서 rank 5가 된다. 300개 pixel 결과와 72개 실제 PnP 결과를 독립 재계산한 차이는 0이다. 이 990개는 동일한 198개 영상 쌍의 반복이며 독립적인 환경 990개를 뜻하지 않는다.

후속 연구에서 우선 바꿀 대상은 loss와 activation이다. 자세 민감도에 맞춘 metric, 부정확한 reference와 representation remainder의 현실적인 상계, no-injection에서 correction을 억제할 별도 validation 설계를 시험해야 한다. 현재 결과는 참조 오차 분리의 유용성을 지지하지만 SLAM 성능 우위를 확보한 결과는 아니다.

## 6 검증과 의미 있는 수정

최종 계약·회귀 테스트는 63개 모두 통과했다. 구성은 A 13, B 15, C 19, 공통 영상 기하 7, 영상 B 5, 영상 C 4다. 원시 CSV에서 별도로 재계산한 집계·분모·구간·split 검사는 539개 통과했다. 이 개수는 코드와 집계 검사 수이며 독립적인 성능 실험 수가 아니다.

| 수정 대상 | 최초 결과 또는 문제 | 수정과 영향 |
| --- | --- | --- |
| C 작은 신호 행렬 | H=[1e-12,2e-12]ᵀ에서 식별 가능함에도 K=0, signal residual=1, gap=0, converged=True | 제약 열과 우변을 함께 정규화하고 상대 rank 및 원래 제약 feasibility를 검사. 수정 후 K≈[0,5e11], residual=0, primal=dual=5e23 |
| A 영상 최적화 종료 | 350회 상한에서 full 477/594가 gap 목표 미충족 | 2,500회로 수치 상한만 변경. 모델 hash 동일. 남은 95/594 미충족과 최대 gap을 공개하고 최초 결과 보존 |
| 공통 backend 비유한 자세 | None이 아니면 NaN pose도 valid로 처리 가능한 경계 | 반환 validity와 finite pose를 확인한 뒤 state에 반영 |
| 공통 backend RMSE=0 | truthiness 검사로 0이 missing 값과 같게 처리됨 | None 및 finite 여부를 직접 검사하고 0을 올바르게 유지 |

C의 수치 수정 뒤 controlled 주요 집계의 최대 차이는 3.33e-16, seed 지표 차이는 6.16e-15로 기존 결론은 바뀌지 않았다. 수정한 core로 영상 C의 저장 K를 다시 계산한 최대 차이는 4.44e-14다. 초기 잘못된 동작과 수정된 동작은 notes/audit_a_cross_review.md에 함께 남겼다.

공통 기하 테스트는 PnP 방향·단위, pose inverse, product update, 투영 Jacobian, 부족한 대응점 실패, 비유한 자세 차단, 0 RMSE 처리를 검증한다. B는 reference 효과 부호 반전, 단발 개입의 이득이 반복 개입에서 손실이 되는 반례, A/A, 종료시각, 단일 pending 및 거절·취소를 보존한다. C는 nuisance 누출, 비선형 예외, shrinkage, 선택 편향과 관측 MSE/pose MSE 불일치를 검사한다.

scripts/validate_results.py는 제공된 원시 결과만으로 집계를 다시 만든다. 저장한 프로토콜, 모델, 식별자와 source hash는 재현성을 지원한다. 외부 사전등록이나 cryptographic preregistration으로 주장하지 않는다.

최종 문구 검토에서는 C 자세 성능의 비교 대상을 contrast GLS로 명시하고, 위험식의 조건부 평균 가정과 pixel MSE의 평균 방식을 보완했다. 검토 전 보고서도 results/revisions/REPORT_KO_before_scope_review.md에 보존했다. 수정 사항은 계산 결과나 모델을 변경하지 않는다.

## 7 지금 유지할 부분과 다음 연구의 판단 기준

| 방향 | 유지할 구현 | 이번 실험이 드러낸 수정 대상 | 다음 단계에서 필요한 판정 |
| --- | --- | --- | --- |
| A | raw moment, 교차 오차, Q=0, 좌표 일치, full/diagonal/scalar 공정 비교 | 가변 G에 대한 context 부족과 과도한 calibration 반경 | 새 경로에서 정상 손실과 기권률을 함께 낮추면서 강한 단순 baseline보다 이득이 있는가 |
| B | 상태 복제, 공통 종료시각, 정책별 continuation, whole-route 평가 | 단발 native label의 반복 사용, 실제 delay 관측 부재 | 실제 timestamp와 queue 아래 strong heuristic 대비 route-level 이득이 유지되는가 |
| C | nuisance/식별성 검사, covariance 구조, anchor 예산 공정성, 수치 feasibility | pixel loss와 pose loss 불일치, clean-input intercept harm | 자연 오염과 새로운 경로에서 자세 지표를 개선하면서 정상 입력의 harm을 제한하는가 |

세 방향의 이번 결과만으로 연구의 최종 순위를 확정하기는 어렵다. C는 reference 구조와 식별성에 관한 직접적인 통제 증거를 얻었고, B는 실제 키프레임 개입이 바꾼 결과를 관찰했으며, A는 불확실성 설계가 유용한 복원을 전부 제거할 수 있다는 병목을 확인했다. 이는 각 방향을 더 크게 확장하기 전에 해결할 문제를 좁혀준다.

C의 보정은 A의 residual 분포와 calibration을 바꾸고, A의 자세 갱신은 B의 개입 효과를 바꿀 수 있다. 따라서 개별 모듈을 C→A→backend→B 순서로 연결하면 앞선 실험의 모멘트·reference 구조·방문 분포를 다시 검증해야 한다. 현재 패키지는 각각의 기제와 초기 연결 실험을 완료했으며, 결합 시스템의 성능이나 보장을 제공하지 않는다.

알고리즘의 학술적 참신성도 이 구현만으로 확정하지 않는다. Context-dependent uncertainty, learned keyframe control, nuisance elimination, robust linear estimation에는 선행연구가 있다. 현재 연구 기여 후보는 참조 오차와 의사결정의 효과를 같은 평가 계약으로 다루는 구체적인 문제 설정과 검증이며, 강한 기존 방법 대비의 차이는 더 넓은 실험이 필요하다.

## 8 재현과 자료 안내

패키지의 README.md에 설치와 실행 명령이 있다. Python 3.12.14, NumPy 2.3.5, SciPy 1.17.0, OpenCV 4.13.0에서 CPU로 실행했다. 가상환경에서 requirements.txt를 설치한 뒤 다음 명령으로 전체 실험을 재현한다.

    python scripts/run_experiments.py --suite all --download

재실행 결과는 reproduced_results에 저장한다. 제공한 원본 결과는 results에 유지된다. 공식 RGB-D 압축 원자료 합계 약 1.20 GB는 ZIP에 넣지 않았고 다운로드 스크립트를 제공했다. 원자료에서 파생한 기하 배열에는 TUM 출처와 변경 내용을 THIRD_PARTY.md에 명시했다. TUM의 공식 데이터 라이선스 안내는 [데이터셋 홈페이지](https://cvg.cit.tum.de/data/datasets/rgbd-dataset)에 있다.

| 확인할 내용 | 패키지 위치 |
| --- | --- |
| 핵심 알고리즘 | slam_reliability의 a_recovery.py, b_policy.py, c_correction.py |
| 실제 영상 backend | slam_reliability/rgbd_backend.py |
| 실험 재현 코드 | experiments의 run_a.py, run_b.py, run_c.py, run_rgbd_a.py, run_rgbd_b.py, run_rgbd_c.py |
| 전체 test 결과 | results/test_suite_log.txt |
| 집계 독립 검사 | results/validation_summary.json |
| C 원시 출력 재계산 | results/c_validation.json, results/rgbd_c_validation.json |
| B 경계 수정 영향 재검증 | results/rgbd_b_backend_audit.json |
| 데이터·환경 출처 | provenance |
| 수정 전 A 결과 | results/revisions/rgbd_a_350iter |
| 초기/수정 동작과 독립 검토 | notes/audit_a_cross_review.md |
| 상세 방향별 결과 | notes의 A, B, C 및 RGB-D 실험 문서 |

### 외부 근거

아래 자료는 데이터 형식, 기하 관례, 수학적 구성과 선행연구의 경계를 뒷받침한다. 본 보고서의 실험 수치는 이 패키지에서 직접 실행한 결과이며 아래 논문의 실험값이 아니다.

1. Sturm, Engelhard, Endres, Burgard, Cremers. A Benchmark for the Evaluation of RGB-D SLAM Systems. IROS 2012. [공식 데이터셋](https://cvg.cit.tum.de/data/datasets/rgbd-dataset)
2. TUM RGB-D. [파일 형식과 calibration](https://cvg.cit.tum.de/data/datasets/rgbd-dataset/file_formats), [다운로드 목록](https://cvg.cit.tum.de/data/datasets/rgbd-dataset/download)
3. OpenCV 4.13. [Perspective-n-Point pose computation](https://docs.opencv.org/4.13.0/d5/d1f/calib3d_solvePnP.html)
4. Rabiee and Biswas. IV-SLAM. [PMLR 논문](https://proceedings.mlr.press/v155/rabiee21a.html)
5. Learned keyframe decisions in visual odometry. [ECCV 2024 원문](https://www.ecva.net/papers/eccv_2024/papers_ECCV/papers/07633.pdf)
6. Hu and Leus. On a unified framework for linear nuisance parameters. [원문](https://link.springer.com/article/10.1186/s13634-016-0438-8)
7. El Ghaoui and Lebret. Robust Solutions to Least-Squares Problems with Uncertain Data. [원문](https://epubs.siam.org/doi/10.1137/S0895479896298130)
8. De Maio and Lacroix. Simultaneously Learning Corrections and Error Models for Geometry-based Visual Odometry Methods. [원문](https://arxiv.org/abs/2007.14943)
9. Ruland. On the Relation between two Rotation Metrics. [원문](https://arxiv.org/abs/1512.04219)
10. Carlson, Haynsworth, Markham. Generalized Schur complement. [원문](https://doi.org/10.1137/0126013)

실행 기록, 실패 및 무효 구간, 보수성 비용과 강한 baseline 비교를 포함한 현재 결과가 이 초기 단계의 결론이다. 새로운 시험 경로와 실제 backend 계측으로 남은 가설을 검증할 수 있도록 현재 설정과 결과를 보존했다.
