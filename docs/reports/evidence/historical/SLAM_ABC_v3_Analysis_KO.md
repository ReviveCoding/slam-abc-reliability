# SLAM A·B·C v3 구현·실험·종합 분석

작성일: 2026-11-27. 이 보고서는 이번 작업에서 실제 실행한 코드와 저장된 원시 결과를 기준으로 작성했다. 기존 v2 결과, 이번에 새로 등록한 방법, 개발 자료에서 선택한 설정, 결과를 본 뒤 수행한 진단을 구분한다.

## 1. 완료한 작업과 연구 판단

A의 볼록 오차 집합과 최종 자세 검증, B의 동일 상태 분기와 기다리기 비교, C의 식별 가능한 함수 추정과 실제 PnP sampling을 구현했다. 통제 실험, 기존 기록 진단, 새 기록 세 개에 대한 동결 평가, A+C 공통 기준 자세 통합 진단을 완료했다. 원시 결과, 모델·정책·소스 해시, 실행 전후 수정본, 독립 재집계를 함께 보존했다.

이번 결과는 구현 계약과 실험 질문을 더 정확하게 만들었고, 일부 조건의 평균 개선도 확인했다. A는 일부 평균 오차를 줄였으나 실행된 보정에서 집합 포함률이 낮았고 실제 손상도 발생했다. B의 선택된 학습 정책은 새 실영상에서 추가 개입을 전부 보류했다. C의 고정 정책은 알려진 추가 오염 조건에서 새 세 기록 모두의 평균 손실을 줄였다. 다만 현재 full-rank 설계에서 직접 함수 추정은 기존 추정기와 같았으며, loading 강건화에는 분산 비용이 남았다. A+C는 같은 기준 자세에서 최종 행동을 한 번 선택하는 구현을 검증했지만 결합 성능의 추가 이득은 입증하지 못했다. A·B·C 전체의 일관된 개선이나 실제 운용 안전성을 확보한 단계는 아니다.

| 방향 | 이번에 완성한 내용 | 증거가 지지하는 범위 | 확보하지 못한 주장 |
| --- | --- | --- | --- |
| A | 원점 투영, 방향별 최적 축소, 실제 자세 endpoint의 하한 재계산 | 유효한 오차 집합을 주었을 때의 수학적 계약과 통제 검증 | 경험적 집합을 쓴 실영상의 조건부 안전 |
| B | risk 기준 분기, 전체 잔여 구간 효과, 한 번의 학습 개입, 실제 공유 예산 | 개입 효과와 기다리기 효과를 같은 상태·공유 예산 규칙에서 비교 | 실영상 학습 정책의 성능 향상, 추적 실패 제어 |
| C | KH=L·KN=0, loading 불확실성, 명시적 물리 대응점 sampling | 식별성, 주어진 선형 모형의 위험 상한, 실제 sampling 변화 | 자연 편향의 식별, pixel MSE에서 최종 pose로의 보장 |
| A+C | 같은 관측과 같은 T0에서 후보 생성 후 한 번 선택 | 이중 보정 방지, 공통 cap·하한·비용 계약 | 전체 A+B+C SLAM의 결합 우월성 |

BA, loop closure, IMU, 비동기 지도 최적화를 포함한 native SLAM 이식은 이번 산출물의 완료 범위에 포함하지 않았다. 기존에 정한 구성 요소의 성능 확인 조건이 충족되지 않았기 때문이다. 현재 backend는 ORB 특징, RGB-D 대응점, PnP와 keyframe anchoring을 사용하는 재현 가능한 연구용 구현이다. 관련 근거는 `protocol_v3.json`, `slam_reliability/rgbd_backend.py`와 각 구성 요소의 결과 경로에 있다.

## 2. 자료, 분할, 분모와 동결

### 2.1 기존 결과의 보존

복구한 v2 압축 파일의 SHA-256은 `2e751eea174dee573b71dcf303defe2b37295d36cc9a3481a76909cb52ae769a`다. 압축 파일 내부 398개 파일을 검증했고, v3 작업본의 해당 경로를 모두 원본과 같은 바이트로 유지했다. 기존 README와 결과를 덮어쓰지 않고 `README_V3.md`, v3 모듈과 별도 결과 디렉터리를 추가했다. 근거는 `provenance/v3_baseline_sha256.json`과 `results/v3_audits/independent_audit.json`이다.

### 2.2 학습·개발·평가의 역할

| 역할 | 기록 또는 자료 | 사용 방식 |
| --- | --- | --- |
| 학습 | 기존 fr1_xyz | A 중심·형상, B risk 분기 효과, C에 사용한 기존 통제 label 설계 |
| 개발 | 기존 fr1_rpy, fr1_floor, fr1_360 | A 반경·규제 선택, B rpy 규제·margin 선택, C rpy 정책 선택 |
| 기존 기록 진단 | fr1_desk2, fr1_room, fr1_plant | 이전 결과를 이미 본 자료에서의 재검증 |
| 새 기록 평가 | fr1_teddy, fr2_xyz, fr2_desk | 각 구성 요소의 모델과 정책을 고정한 뒤 평가 |

기존 floor·360은 v2에서 calibration 역할을 했더라도 이번에는 이미 관찰한 개발 자료다. 이들을 독립 안전성 검정 자료라고 다시 부르지 않는다. 새 기록은 이번 개발에서 아직 결과를 평가하지 않았던 기록이다. 세 기록만으로 서로 독립인 새 환경 분포나 실제 로봇 운용 전반을 대표한다고 가정하지 않는다.

공식 TUM RGB-D archive에서 RGB 목록의 첫 구간을 stride 3으로 선택하고, 20 ms 이내의 가장 가까운 depth를 연결해 기록마다 240개 프레임을 추출했다. 각각 약 23.89, 23.90, 23.91초다. 전체 recording을 평가한 결과가 아니다. 선택은 참조 자세의 정확도나 알고리즘 성능을 사용하지 않았다. ORB 최대 특징 수 1,800, fastThreshold 15와 기존 카메라 설정을 유지했다.

등록된 depth에 대해 ROS 기본 내부 파라미터 fx=fy=525, cx=319.5, cy=239.5와 PNG depth scale 5,000을 사용했다. 추가 undistortion이나 upstream depth 배율을 중복 적용하지 않았다. 이 선택은 [TUM 공식 file formats](https://cvg.cit.tum.de/data/datasets/rgbd-dataset/file_formats)의 등록 depth 안내에 따른다. 원본 URL, archive·선택 이미지·특징 cache 해시는 `data_v3`의 각 `subset_manifest.json`에 있다.

### 2.3 참조 자세의 결측과 데이터 수정

fr2_xyz groundtruth에는 서로 다른 자세가 같은 timestamp를 가진 그룹 8개가 있었다. 기존 Slerp는 엄격히 증가하지 않는 시간 때문에 실행을 중단했다. 원본 groundtruth는 수정하지 않았다. 새 offline loader는 중복 timestamp를 감사하고, 상충하는 endpoint를 쓰는 질의와 50 ms보다 긴 보간 간격을 평가에서 제외한다. 동일한 회전을 나타내는 부호 반대 quaternion은 같은 자세로 처리한다. 정책이나 estimator에 참조 유효성 정보를 넣지 않는다.

| 새 기록 | 선택 프레임 | 참조가 있는 프레임 | 참조가 있는 인접 pair | A 평가 가능한 행 |
| --- | --- | --- | --- | --- |
| fr1_teddy | 240 | 240 | 239 | 714/717 |
| fr2_xyz | 240 | 240 | 239 | 717/717 |
| fr2_desk | 240 | 198 | 188 | 564/717 |

fr2_xyz의 선택 timestamp 240개는 상충하는 endpoint를 사용하지 않아 전부 평가 가능했다. fr2_desk에서는 42개 프레임이 긴 참조 보간 간격 때문에 제외됐고, 양 끝 참조가 필요한 인접 pair는 51개가 제외됐다. A의 세 오염 반복을 적용하면 153행이다. Teddy의 A 제외 3행은 하나의 pair에서 발생한 baseline 추정 실패의 세 반복이다. 참조 결측과 추정 실패는 다른 사유로 보존했다. 근거는 `results/v3_shared`의 reference audit와 geometry NPZ다.

### 2.4 사전 고정과 재현 범위

전체 계획을 먼저 `protocol_v3.json`에 기록했다. A·B·C는 각각 학습·개발 이후 source, model, policy, protocol을 고정했다. 새 평가의 결과를 보고 모델을 다시 맞추거나 실패한 기록을 다른 기록으로 교체하지 않았다. C의 freeze는 09:44:53 UTC, B는 09:46:24 UTC이며 A의 최종 평가 전 receipt도 보존했다.

A는 source·모델·개발 입력을 사전에 고정했지만 새 입력 해시를 별도의 사전 receipt로 남기지는 않았다. Bundle을 읽을 때 계산한 해시를 완료 summary에 저장했다. 따라서 A에 대해 별도 사전 입력 등록 문서가 있었다고 주장하지 않는다. A+C의 시간 집계와 빈 집합 입력 검증 수정은 결과를 본 뒤 수행한 명시적 수정으로, 원래 source·freeze·결과를 보존하고 전후 결과 동일성을 확인했다.

새 recording 3개, 물리 pair, 오염 반복, label seed와 sampler seed는 서로 다른 단위다. 같은 pair의 반복을 독립 recording으로 세지 않는다. 실제 기록의 신뢰구간을 프레임 bootstrap으로 부풀리지 않았으며, 소수 기록 결과는 기술적 비교로 보고한다.

## 3. A: 오차 집합에서 최종 보정까지

### 3.1 구현한 목적과 수학적 조건

기존 가중치 W=diag(1,1,1,0.1,0.1,0.1)를 유지하고, q=√W e, v=√W d로 둔다. 오차 집합은 다음 형태다.

\[
\mathcal E=\mu+S\mathbb B_2+\operatorname{range}(U)+\eta\mathbb B_2.
\]

U는 경계가 주어지지 않은 방향이다. 이를 작은 분산으로 바꾸지 않는다. U의 방향과 직교하는 보정에 대해 이차 gain의 하한은 다음과 같다.

\[
\Gamma(v)=-2\mu^\top v-2\|S^\top v\|_2
-2\eta\|v\|_2-\|v\|_2^2.
\]

직교하지 않으면 유한한 최악 경우 이득을 주장할 수 없다. 관측과 가정이 양립하지 않아 집합이 비어 있을 때도 양의 하한을 선언하지 않고 보정을 보류한다. 원점을 포함하는 대칭 집합에서는 원점 투영이 0이 되므로, 중심이나 방향 정보를 전혀 주지 않은 상태에서 유의미한 안전 보정을 자동으로 얻을 수 없다.

비어 있지 않은 닫힌 볼록 집합에서 원점의 투영을 q₀라고 하면, 제약 없는 이차 minimax 문제의 해는 v=−q₀이고 최적값은 ∥q₀∥²다. 투영의 일차 조건으로 모든 q∈E에 대해 q₀ᵀq≥∥q₀∥²이므로 해당 보정은 그 하한을 달성한다. 반대로 실제 오차 후보 q₀를 대입하면 어떤 v도 그 값보다 큰 최악 경우 이득을 만들 수 없다. 이는 표준 볼록 투영 구조를 이 문제에 적용한 것으로, 투영 연산 자체를 새 이론으로 주장하지 않는다. 관련 배경은 [Parikh와 Boyd의 Proximal Algorithms](https://web.stanford.edu/~boyd/papers/pdf/prox_algs.pdf)다.

구현은 SVD로 무경계 방향을 제거하고, 작은 타원체 투영의 단조 방정식을 풀어 q₀를 계산한다. 기존 Gz·geometry 회귀 후보 방향은 유지하면서 같은 하한을 최대로 하는 ray 축소를 함께 비교한다. 이동 0.03 m, 회전 0.05 rad의 상한은 하나의 공통 배율로 적용한다. 상한을 적용한 뒤의 투영이 두 블록 제약 하에서 전역 최적이라고 주장하지 않는다.

### 3.2 유한 회전과 실제 endpoint 검증

보정은 내부 optimizer의 SE(3) twist를 그대로 쓰지 않고 실제 기준·후보 자세에서 다시 계산한다.

\[
e=(p_0-p_{ref},\operatorname{Log}(R_{ref}^{\top}R_0)),\quad
d=(p_1-p_0,\operatorname{Log}(R_0^{\top}R_1)).
\]

등방 회전 가중치에서 SO(3) 지수 사상의 경로 길이 부등식은 최종 회전 손실을 이 좌표의 이차 상한으로 연결한다. 따라서 집합이 실제 e를 포함한다면 최종 자세 gain은 Γ 이상이다. 이 관계는 여기서의 좌표, principal rotation log와 등방 회전 가중치에 대한 것이다. 비등방 회전 가중치, 이동·회전 교차항 또는 다른 내부 좌표에 자동으로 확장하지 않는다. Lie-group 좌표의 배경은 [Solà 등의 micro Lie theory](https://arxiv.org/abs/1812.01537)를 참고했다.

회전행렬과 homogeneous bottom row도 검사한다. 무경계 방향의 직교·rank 판정은 선언된 부동소수 허용오차를 쓰며 interval arithmetic에 의한 기계적 증명은 아니다. 참조 반경 η 역시 같은 q 좌표에서 정당한 경계가 주어졌을 때만 해석할 수 있다. 실제 TUM 참조 오차의 확인된 경계를 확보한 것은 아니다.

### 3.3 통제 실험

3개 생성 seed, 두 기하 조건, 두 참조 반경 조건, 조건당 128개 route와 route당 16프레임을 실행했다. 독립 생성 route set은 1,536개, 입력 프레임은 24,576개, 방법별 결과 행은 147,456개다. 한 route 안의 프레임은 상관되며 서로 다른 η 조건은 별도 생성 draw다.

알려진 관측 연산자와 noise 경계로 만든 유효 집합에서는 ray·projection·selector의 관측 손상과 유한 회전 하한 위반이 0이었다. Noise 반경을 의도적으로 5배 작게 만든 음성 대조군은 최대 약 0.0005013만큼 이득 하한을 과장했다. 이 반례는 집합이 틀릴 때 최종 수식만으로 안전성을 복구할 수 없다는 점을 확인한다.

η=0, full anisotropic 조건에서 평균 손실 감소는 center ray 5.3221%, projection 5.2915%, selector 5.3173%였다. Rank-deficient 조건에서도 projection이 ray의 실제 평균 이득을 일관되게 앞서지 않았다. 최악 경우 이차 하한을 최적화하는 목표와 특정 생성 분포의 실제 평균 손실은 다르다. 근거는 `results/v3_a/controlled/summary.json`, `route_metrics.csv`, `frame_metrics.csv`다.

### 3.4 실영상의 경험적 집합

중심은 xyz에서 학습한 기하 특징 ridge 회귀다. rpy로 선택한 규제는 0.001이다. 잔차 형상은 xyz에서 만들고 rpy·floor·360의 record별 잔차 점수 분위수 중 최대값으로 반경을 정했다. 후보 q=0.50, 0.80, 0.90, 0.95 중 각 개발 기록의 평균 gain이 음수가 아니고 심한 손상 비율이 0.15 이하이며, 기록 동일 가중 평균 gain이 엄격히 양수인 후보를 비교했다. 심한 손상은 gain < −0.001로 정의한다. 통과 후보 중 기록 동일 가중 평균 gain이 최대인 q=0.50을 primary로 선택했다. 통과 후보가 없으면 정확한 무보정을 고정하도록 했다. q=0.90은 별도 고정 secondary다.

Primary 개발 개선은 rpy 약 0.02147%, 360 약 0.01322%, floor 0%로 작았다. q=0.90·0.95는 개발에서 전부 보류했다. 여기서 q는 경험적 반경의 구성 인자다. 50% 또는 90%의 실제 안전 확률을 뜻하지 않는다.


### 3.5 기록별 A 결과

| 평가 | 기록 | 손실 감소 | 유효 행 | 보정 행 | 손상/보정 | 집합 포함/보정 |
| --- | --- | --- | --- | --- | --- | --- |
| 기존 | desk2 | +0.030% | 636 | 4 | 0/4 | 0/4 |
| 기존 | room | -2.107% | 717 | 15 | 8/15 | 0/15 |
| 기존 | plant | +1.101% | 717 | 9 | 5/9 | 0/9 |
| 신규 | fr1_teddy | +4.043% | 714 | 27 | 7/27 | 2/27 |
| 신규 | fr2_xyz | +0.000% | 717 | 0 | 0/0 | 0/0 |
| 신규 | fr2_desk | +0.016% | 564 | 1 | 0/1 | 0/1 |


손실 감소율은 같은 유효 행에서 무보정 손실의 합과 보정 손실의 합을 비교한 값이다. 양수가 개선이다. 0/0은 해당 비율을 정의할 수 없는 보류 상태다. 보정 행은 세 오염 변형의 행 수이며 독립 로봇 개입 수가 아니다.

가장 중요한 관찰은 주변 포함률과 보정 시 포함률의 차이다. 기존 세 기록의 primary 보정 4·15·9행은 전부 집합 밖이었다. 더 큰 q=0.90 집합도 전체 포함률은 약 95.7∼97.2%였지만 실행된 보정은 모두 집합 밖이었다. Room의 q=0.90 보정 두 개는 모두 손상됐다.

새 teddy의 primary 평균 손실은 4.0425% 줄었지만 보정 27행 중 손상은 7행, 조건부 손상 비율은 25.93%다. 보정 시 포함은 2/27에 불과하다. 전체 유효 행의 포함률도 46.64%였다. fr2_desk의 보정 한 개는 실제 손실을 줄였지만 집합 밖에서 실행되어 선언한 양의 gain 하한에는 못 미쳤다. 하한 과장은 teddy 최대 0.0028222, desk 약 0.0000067944였다.

고정 q=0.90 secondary는 teddy에서 2.5631% 개선, 보정 7행 중 손상 1행, 보정 시 포함 0/7이었다. 다른 새 기록에서는 전부 보류했다. 관측된 손상 행은 집합 밖에서 발생했다. 따라서 이 결과는 유효 집합을 전제로 한 계산 계약과 경험적 집합의 실제 선택 조건부 유효성을 구분해야 한다는 증거다.



동일 입력에서 고정된 기존 후보와 비교하면 다음과 같다.

| 신규 기록 | v2 Gz 회귀 | v2 기하 회귀 | v3 primary | v3 q=0.90 |
| --- | --- | --- | --- | --- |
| fr1_teddy | +2.721% | +5.199% | +4.043% | +2.563% |
| fr2_xyz | -22.415% | -42.574% | +0.000% | +0.000% |
| fr2_desk | -6.653% | -31.886% | +0.016% | +0.000% |


새 selector는 두 fr2 기록에서 보류해 기존 후보의 큰 평균 악화를 피했다. Teddy에서는 기하 회귀의 평균 개선이 더 크다. 기존 room의 악화도 함께 남아 있으므로 보편적 우월성을 선언할 수 없다.

A의 primary 집합 구성·선택 stage median은 새 세 기록에서 약 0.254, 0.278, 0.375 ms였다. 특징·기하 계산과 미리 계산한 ridge 방향은 제외한 시간이다. 전체 운용 지연으로 해석하지 않는다. 근거는 `results/v3_a/rgbd`의 prospective·historical CSV와 summary, 두 coverage audit와 `notes/A_v3_METHOD.md`다.

## 4. B: 지금 개입할 것인가, 기다릴 것인가

### 4.1 동일 상태에서의 두 분기

Risk 정책을 기준으로 pose, keyframe pose·index, 사용한 예산, 관측 history, 진행 중인 실패 길이와 지금까지의 최대 실패 길이를 복제했다. 한 분기는 현재 keyframe을 추가하고, 다른 분기는 추가하지 않는다. 두 분기 모두 같은 마지막 프레임까지 같은 risk 코드로 진행한다. 개입 때문에 이후 risk 판단과 상태가 달라지는 효과를 전부 포함한다.

미개입 분기가 원래 risk suffix를 정확히 재현해야 label을 받아들인다. 새로 계산한 실제 xyz 50개, rpy 51개와 통제 자료 578개, 합계 679개 분기에서 이 계약을 검증했다. 기존 native 기준 분기의 효과를 risk 기준의 효과로 대체하지 않았다.

평가 시작 프레임을 기준으로 세 프레임 간격의 합법적인 기회에서만 학습 개입을 허용했다. Risk가 현재 삽입하지 않고 예산이 남아 있어야 한다. Teacher는 현재보다 엄격히 뒤에 있는 기회 중 keyframe age가 4 이상인 첫 기회를 선택한다. 결과를 본 뒤 미래 gain이 가장 큰 시점을 teacher로 고르지 않는다. Label 생성에는 미래 결과가 필요하지만 실행 정책은 현재 관측 특징과 동결 예측만 쓴다.

학습 개입은 최대 한 번이다. Risk 자체의 추가 삽입과 학습 삽입은 같은 floor(0.2×평가 프레임 수) 예산에서 실제 차감한다. Native 삽입은 별도로 센다. 한 번의 학습 개입이 이후 risk 상태를 바꾸므로 전체 추가 삽입 수의 차이가 반드시 한 개 이하인 것은 아니다.

### 4.2 지표와 정책 판정

U는 valid 추적과 참조가 모두 있는 프레임에서 위치 오차 5 cm, 회전 오차 5도 이내인 시간을 적분한다. Q는 같은 프레임에서 연속 품질 1/(1+max(위치/5 cm, 회전/5도)²)을 적분한다. F는 추적 실패 시간, M은 최장 연속 실패 시간이다. M은 진행 중 streak와 이전 최대값을 이어받아 증가량으로 계산한다. 참조 결측은 별도 시간으로 기록하며 tracker failure로 바꾸지 않는다.

정책은 현재 개입의 기준 정책 대비 예측 U 효과와 기다리기 대비 예측 차이가 모두 margin을 넘어야 실행한다. 예측 F·M 증가가 양수가 아니어야 하고, 표준화 특징의 지원 범위 조건도 통과해야 한다. 이 조건은 경험적 예측 gate다. 위험 확률의 상한이나 안전성 certificate가 아니다.

정확한 전체 이력의 비음수 advantage를 안다는 최적 정지 관계와, 유한 자료로 예측한 advantage를 써서 얻는 실제 정책 성능은 다르다. 최적 정지에서 continuation value를 근사하는 기존 연구는 [Tsitsiklis와 Van Roy](https://web.stanford.edu/~bvr/pubs/stop.pdf)를 참고했다. Keyframe 선택 자체를 학습 문제로 만드는 접근도 [Reinforcement Learning Meets Visual Odometry](https://arxiv.org/abs/2407.15626)에 선행 사례가 있다.

### 4.3 최초 설계에서 바꾼 중요한 부분

같은 특징, 정규화와 ridge penalty를 사용하는 선형 fitting operator A에 대해 A(y_now−y_wait)=Ay_now−Ay_wait다. 직접 차이를 학습하는 ridge와 두 값을 학습한 뒤 빼는 ridge는 같은 추정기다. 이 등가성을 새로운 알고리즘의 차이로 표현하면 안 된다.

원래 비교를 등가성 대조군으로 보존했다. 최대 예측 차이는 통제 7.77×10⁻¹⁶, 실영상 1.22×10⁻¹⁵다. 수정한 비교는 두 방식에 같은 affine Huber 손실을 적용한다. 같은 학습 행, 정규화, penalty, Huber threshold, baseline 효과 head, failure head를 공유한다. Direct와 two-value 모두 utility head 두 개를 사용한다. 비선형 residual 영향 함수 때문에 등가는 깨지지만, 성능 우위가 자동으로 생기는 것은 아니다.

통제에서는 λ=100, margin=0초, 실영상에서는 λ=100, margin=0.1초를 개발 자료로 선택해 고정했다. Huber threshold는 학습 now-effect의 MAD에서만 계산했다. 원래 설계와 수정 이유는 `notes/B_v3_design_changes.md`에 있다.

### 4.4 통제 실험 결과

16개 학습 route, 8개 개발 route, 32개 test route, 16개 shift route를 사용했다. 각 route는 120프레임이며 이미지 기반 SLAM이 아닌 기존 관측 수준 fixture다.

| 비교 | Test 평균 U 차이 | Shift 평균 U 차이 | 해석 |
| --- | --- | --- | --- |
| Direct Huber − risk | +0.293750초 | +0.181250초 | 일부 통제 조건의 이득 |
| Direct Huber − aggressive | −0.962500초 | −0.818750초 | 강한 삽입 기준의 평균 U에 미달 |
| Direct Huber − two-value Huber | +0.406250초 | +0.012500초 | matched estimator 우월성 미확인 |

Test에서 risk 대비 9승·4패·19동률이며 최악의 차이는 −0.8초였다. 고정한 모델에 대해 독립 생성 route를 재표본화한 기술적 95% 구간은 risk 비교 [0.02805, 0.66562]초다. Two-value 비교 구간은 [−0.2875, 1.10625]초, shift는 [−0.51891, 0.45625]초로 0을 포함한다. 새 학습 자료로 모델을 다시 맞추는 불확실성까지 반영한 구간은 아니다.

Aggressive는 같은 상한 안에서 실제로 더 많은 삽입을 사용한다. 따라서 같은 허용 예산의 강한 정책 대조군이지만 실현된 행동 수까지 같은 비교는 아니다. 이 통제 fixture에서는 F와 M이 전부 0이다. 실패 지표가 늘지 않았다는 결과를 실패 복원 능력의 검증으로 바꾸지 않는다. 근거는 `results/v3_b/controlled`, `post_evaluation_diagnostics.json`과 `notes/B_v3_results.md`다.

### 4.5 새 실영상 결과


| 신규 기록 | Risk U | Direct Huber U | Aggressive U | 추적 실패 F | Direct 추가 개입 |
| --- | --- | --- | --- | --- | --- |
| fr1_teddy | 0.900694 | 0.900694 | 1.599689 | 3.700072 | 0 |
| fr2_xyz | 23.901416 | 23.901416 | 6.101349 | 0.000000 | 0 |
| fr2_desk | 5.600269 | 5.600269 | 8.404297 | 0.000000 | 0 |


시간 단위는 초다. Primary direct는 기존 세 기록과 새 세 기록에서 모두 추가 개입을 보류해 risk와 같다. 이 상태는 학습으로 실영상 U를 개선했다는 결과가 아니다. Fr2_xyz에서 aggressive가 크게 나빠지므로 세 기록 평균만 취하면 direct가 aggressive보다 4.765681초 좋게 보인다. 그러나 그 한 기록을 제외하면 평균 차이는 −1.751512초다. 모델의 일반적 우월성으로 해석할 수 없다.

Teddy에서 실제 추적 실패 3.700072초가 발생했고 모든 비교 정책에서 같았다. 실제 train xyz 50개 effect label의 F·M 좌표는 모두 0이어서 failure head도 0이다. 개발 rpy에는 비영 F effect 5개와 M effect 4개가 있었지만 이를 이용해 failure head를 다시 학습하지 않았다. 따라서 새 실패 상황의 위험을 학습해서 제어했다고 볼 근거가 없다.

학습 정책은 보류하더라도 매 프레임 특징·head 계산 비용을 지불한다. 저장된 registration cost, 실제 wrapper wall time과 policy feature time을 구분했다. 캐시가 있는 offline 재생과 동시 실행 host의 시간은 실제 비동기 SLAM 지연이나 실시간성의 증거가 아니다. 근거는 `results/v3_b/rgbd`의 frame·route CSV와 동결 모델, `results/v3_b/independent_audit.json`이다.

## 5. C: 무엇을 식별할 수 있고, 자세에 어떤 영향을 주는가

### 5.1 계수 전체 대신 필요한 함수의 식별성

주어진 선형 모형 y=Hβ+Nν+bu+ε에서 목표는 Lβ다. 선형 추정기 Ky는 KH=L, KN=0을 만족해야 한다. 전체 β가 식별되지 않아도 L이 모호한 방향을 제거하면 필요한 함수는 식별될 수 있다. 반대로 target의 nullspace leakage를 확인하지 않은 채 pseudoinverse가 반환한 유한 covariance를 확신으로 해석하지 않는다.

현재 실제 label 설계는 네 개의 비영 강도 slope가 모두 식별된다. 보존한 같은 label로 새 direct functional과 기존 v2 zero_offset_robust 구현을 다시 적합했을 때 K·계수 차이는 세 label seed 모두 정확히 0이었다. 이전 실행에서 저장한 모든 계수 파일과 비트 단위로 같다는 주장은 아니다. 같은 고정 위험 행렬 R에서 양의 정부호 출력 metric을 바꾸는 것도 BLUE 연산자 자체를 바꾸지 않는다. 여기서 직접 함수 표기는 계약과 부분 식별 가능성을 명확히 하지만 현재 full-rank 실험에서 새 정보를 만들어 내지 않는다.

관측 source feature로 정의한 L과, 알 수 없는 물리 L의 불확실성은 구별했다. 실제 보정은 전자를 사용한다. 후자는 별도 통제 민감도 검사에서 가능한 모든 affine target 방향이 모호한 계수 방향을 없애는지 확인한다. Pixel target이 식별되지 않아도 국소 pose effect GLβ만 식별될 수 있지만, 이는 국소 선형 효과의 식별성이다. 최종 nonlinear pose의 개선 보장은 아니다.

### 5.2 Loading 방향이 틀릴 수 있을 때

b=b₀+Dv, |u|≤ρ, ∥v∥≤δ를 두고 δ>0에서 다음 보수적 위험 행렬을 사용했다.

\[
R_{\delta,\zeta}=\Sigma+\rho^2\left[(1+\zeta)b_0b_0^\top+
(1+\zeta^{-1})\delta^2DD^\top\right],\qquad\zeta>0.
\]

이는 Young 부등식으로 얻는 이차 상한이다. 원래 loading uncertainty ball의 exact minimax를 푼 결과라고 하지 않는다. δ=0에서는 별도 분기로 Σ+ρ²b₀b₀ᵀ를 정확히 복원한다. ζ=1을 고정하면 δ→0의 양의 쪽 극한에는 nominal loading inflation이 남는다. 이 상한의 보수성과 분산 비용을 함께 해석해야 한다. 위험 행렬 K R Kᵀ도 순수 noise covariance KΣKᵀ와 다르다. 관련 표준 최적화 배경은 [Boyd와 Vandenberghe](https://web.stanford.edu/~boyd/cvxbook/)를 참고했다.

### 5.3 통제 설계 48개의 결과

각 독립 설계에 다섯 scenario를 같은 noise로 적용했다. 독립 단위는 48개 설계이며 240개 환경이 아니다. 다음 수치는 별도 target feature에서의 pixel correction MSE다.


| 조건 | Nominal functional | Loading robust | 차이의 기술적 95% 구간 |
| --- | --- | --- | --- |
| 명목 loading | 0.031615 | 0.037343 | [0.003268, 0.008418] |
| 가정 반경 안 변화 | 0.037977 | 0.037052 | [-0.00452, 0.002742] |
| 가정 반경 밖 변화 | 0.058325 | 0.036941 | [-0.028001, -0.015497] |
| Anchor 공통 offset | 0.031615 | 0.037343 | [0.003268, 0.008418] |
| Bounded nuisance amplitude 0 | 0.029502 | 0.036491 | [0.004865, 0.009338] |


Loading 강건화는 명목 조건에서 분산 비용을 지불했다. 반경 안 변화의 작은 평균 개선은 기술적 구간이 0을 포함한다. 반경 밖에서 관찰한 큰 개선은 경험적 결과이며 그 반경을 벗어난 모형 보증은 붙일 수 없다. Anchor offset 불변성은 해당 nuisance를 제거하는 제약의 효과다. 이를 새 slope 학습의 성능 향상으로 설명하지 않는다. 근거는 `results/v3_c/controlled`와 `fit_audit.json`이다.

### 5.4 실제로 다른 대응점을 쓰는 PnP 비교

이전 v2에서는 전역 OpenCV RNG seed를 달리 요청해도 실제 legacy sampler 출력이 바뀌지 않았다. 이번에는 각 pair의 물리 대응점 ID로 48개의 6점 EPNP subset을 명시적으로 만든다. Seed 101과 211은 실제로 다른 schedule을 사용한다. 같은 조건의 방법들은 같은 물리 schedule을 공유한다. 입력 행 순서를 바꿔도 ID에 따라 canonical sorting해 같은 물리 문제를 재현한다.

Inlier threshold는 3 pixel, 최소 inlier는 8개, 후속 LM 반복 상한은 20회다. 최종 selected inlier의 양의 depth도 확인한다. 매번 초기 자세, 선택 가설, inlier ID, schedule hash, 실패와 실제 시간을 저장했다. 같은 수정 pixel은 offline 비교에서 캐시로 재사용하지만, 알고리즘의 online 비용은 관측 정책 한 번과 PnP 한 번으로 구분했다. 캐시가 영점 동일성을 감추지 않는지 별도의 두 실제 PnP 호출로도 검사했다.

C 학습 label은 기존 xyz 설계의 weak 192개와 anchor 20개를 이용한 통제 생성 label이다. 실제 영상의 자연 reference 오류나 자연 pixel 편향을 실측하여 학습한 label이 아니다. 실제 TUM 대응점에 알려진 추가 성분을 넣는 실험이라는 범위를 유지한다.

개발은 rpy에서 균등 선택한 48개 pair, label seed 11·23·37, 두 실제 sampler, k=0·1이다. 13개 사전 후보 중 nominal functional α=1이 선택됐다. 개발 평균 bounded loss는 무보정 0.0001058787, primary 0.0001002017이다. 선택된 adaptive 정책은 risk multiplier 0.5이며 개발에서는 세 multiplier 모두 α=0.5로 같았다. 개발 결과만으로 기하 적응 행동의 독자적 이득을 주장할 수 없다.

k=0은 실험자가 추가한 성분이 0임을 아는 조건이다. 자연 영상이 깨끗하다고 감지하는 기능이 아니다. 이 정보를 쓰는 정책은 입력 pixel과 C 무보정 PnP 출력을 정확히 보존한다. A+C의 ROI 제외 baseline과 같은 자세라는 뜻은 아니다. 기존 절편 정책은 원래 동작을 유지한 raw comparator로 두었으므로, 그 차이를 direct functional의 재매개화 효과로 돌리지 않는다.

### 5.5 실제 기록의 C 결과

아래 표는 k=1, 참조가 있는 pair만의 비교다. 각 pair의 세 label·두 sampler 반복을 동일하게 집계했다. 참조가 있는 pair의 estimator 실패는 bounded loss 1로 남긴다. 참조가 없는 행을 loss 1로 채운 원래 raw aggregate의 절댓값은 이 표에 사용하지 않는다. 손실은 min(weighted pose loss, 1)이며 감소율 양수가 개선이다.


| 평가 | 기록 | 무보정 손실 | Primary 손실 | 손실 감소 | 손상 비율 | PnP 실패 행 |
| --- | --- | --- | --- | --- | --- | --- |
| 기존 | desk2 | 0.00041317 | 0.00039205 | +5.111% | 34.04% | 0 |
| 기존 | room | 0.00027399 | 0.00027202 | +0.717% | 34.73% | 0 |
| 기존 | plant | 0.00025391 | 0.00023787 | +6.316% | 37.66% | 0 |
| 신규 | fr1_teddy | 0.00077993 | 0.00072990 | +6.415% | 41.84% | 0 |
| 신규 | fr2_xyz | 0.00001736 | 0.00000683 | +60.657% | 6.21% | 0 |
| 신규 | fr2_desk | 0.00004372 | 0.00002817 | +35.556% | 13.03% | 0 |


새 세 기록에서 primary의 평균 bounded loss는 3개에서 줄고 0개에서 늘었다. 평균의 방향과 pair별 손상은 별개다. 세 기록이라는 작은 분모와 통제 label·주입 성분의 범위를 넘어 일반화하지 않는다. 손상 비율의 분모는 desk2의 참조 유효 212개 pair에 대한 1,272개 반복 행, room·plant·teddy·fr2_xyz 각각 239개 pair에 대한 1,434개 반복 행, fr2_desk 188개 pair에 대한 1,128개 반복 행이다. 한 물리 pair에서 한 번이라도 손상된 비율과는 다르다.



각 비교 정책의 k=1 상대 위치 RMSE는 다음과 같다. 단위는 mm이며 유효 pose·참조 행에서 계산했다. 실패 수는 위 표와 원시 결과에서 별도로 확인해야 한다.

| 신규 기록 | 무보정 | Legacy contrast | Legacy robust | Primary | Loading α=1 | Adaptive | 추가 성분 oracle |
| --- | --- | --- | --- | --- | --- | --- | --- |
| fr1_teddy | 27.477 | 26.654 | 26.722 | 26.674 | 26.832 | 27.119 | 26.477 |
| fr2_xyz | 3.150 | 2.211 | 2.208 | 2.208 | 2.420 | 2.453 | 2.171 |
| fr2_desk | 5.881 | 4.892 | 4.877 | 4.862 | 5.068 | 5.110 | 4.880 |


기존 기록에서는 primary의 평균 bounded loss가 모두 줄어도 손상 비율은 desk2 약 34.0%, room 약 34.7%, plant 약 37.7%였다. 추가 성분을 정확히 제거한 oracle도 room의 평균 pose loss를 악화시켰다. 추가한 pixel 성분을 정확히 제거하는 것과 자연 오차·기하·inlier 선택을 거친 최종 자세의 개선은 같지 않다. 원인별 기여는 별도 진단으로 제한해서 해석한다.

새 기록의 k=1 bounded loss를 기록마다 같은 비중으로 평균하면 legacy contrast는 0.0002547431, primary는 0.0002549679다. 따라서 주 정책은 모든 기존 비교 방법을 앞서지 않는다. Legacy robust와의 차이도 작고 fr2_xyz에서는 legacy robust가 근소하게 낫다. Primary의 개선율 6.41%, 60.66%, 35.56%는 무보정 대비 수치이며 새 functional 재매개화의 추가 기여를 뜻하지 않는다.

선택된 adaptive 정책은 기존·신규 실제 기록의 모든 k=1 pair에서 α=0.5를 선택했다. 이번에 관측한 동작은 고정 절반 보정과 같았다. 새 세 기록의 손상 비율은 37.38%, 0.56%, 5.50%로 primary보다 낮았지만 평균 손실은 각각 더 컸다. 손상 빈도와 평균 이득 사이의 교환이 확인됐으며 관측 기하마다 다른 강도를 선택하는 이득은 확인되지 않았다. Loading robust α=1도 새 세 기록 모두에서 primary보다 평균 손실이 높았다.

모든 실제 결과의 분모와 label·sampler별 변동은 `results/v3_c/analyze_c_v3.py`의 분석과 `results/v3_audits/independent_audit.json`에서 재집계했다. 특정 label 또는 sampler에서 좋은 수치만 primary로 선택하지 않았다. 손상 비율은 물리 pair·label·sampler의 조건부 반복 행에서 계산하며, 이 반복을 독립 pair로 늘려 세지 않는다.

### 5.6 Inlier mask와 initializer를 나눈 진단

정책 고정 이후, 미리 정한 rpy 48개 개발 pair에서 label 11, sampler 101, k=1을 사용해 원래·보정 mask와 원래·보정 initializer의 2×2 LM 비교를 수행했다. 모든 분기는 같은 보정 pixel을 보며 총 192회 LM을 실행했다. 실패는 0이고 선택 EPNP 가설은 15/48에서 달랐다.

Mask를 고정한 initializer 교체의 최종 pose-chart 변화 median은 약 2.5×10⁻¹¹이었다. Initializer를 고정한 mask 교체의 median은 7.23×10⁻⁴, 최대 6.74×10⁻³이었다. 이 개발 slice에서는 mask 선택 변화가 더 큰 원인이라는 진단이다. 이 norm은 이동·회전 성분을 섞은 지정 chart의 진단량이며 metre로 부르지 않는다.

고정된 baseline mask에서 regularized Gauss-Newton surrogate의 median 오차는 7.17×10⁻⁵였다. 저장된 corrected branch는 최대 행렬 오차 1.38×10⁻¹⁰으로 재현됐다. Hard inlier 선택을 통과하는 전역 미분의 검증은 아니다. PnP implicit differentiation을 다루는 [BPnP](https://arxiv.org/abs/1909.06043)의 정확한 미분과 이번 국소 surrogate를 같은 것으로 표현하지 않는다. 근거는 `results/v3_c/development_fixed_branch_summary.json`과 대응 CSV·NPZ다.

## 6. A+C 공통 기준 자세 통합

각 기록의 균등한 48개 pair, label seed 11, sampler 101, k=0·1을 미리 정했다. A와 C가 다른 오염 관측을 보거나 서로 다른 기준 자세를 기준으로 gain을 합산하는 문제를 피하기 위해 C의 동일한 주입 관측에서 A trusted-ROI baseline T0를 새로 계산했다. 같은 관측에서 A 후보와 C corrected-PnP 후보를 생성했다.

최종 동작은 none, A 후보, C 후보 중 A의 같은 오차 집합에서 양의 support 하한이 가장 큰 하나다. C의 실제 endpoint도 같은 이동·회전 cap을 적용한 뒤 다시 점수화한다. C의 계수 covariance를 A의 baseline pose 오차 covariance로 대체하지 않는다. C 무보정 scheduled-PnP도 별도 비교해 단순히 더 많은 대응점을 쓰는 효과와 구분했으며 이 비교 후보는 selector에 넣지 않았다.

이 실험의 A 집합은 A가 개발했던 ROI noise와 다른 C 주입 관측에도 적용된다. 따라서 분포 변화가 있는 진단이며 실제 포함률을 가정할 수 없다. A+C가 선택한 양의 하한도 집합이 틀리면 실제 gain을 보증하지 못한다.


| 평가 | 기록 | k=1 손실 감소 | 보정/평가 pair | 손상 pair | C 후보 선택 |
| --- | --- | --- | --- | --- | --- |
| 기존 | desk2 | +0.00000% | 0/47 | 0 | 0 |
| 기존 | room | +0.38903% | 1/48 | 0 | 0 |
| 기존 | plant | +0.00000% | 0/48 | 0 | 0 |
| 신규 | fr1_teddy | -0.00215% | 2/47 | 1 | 0 |
| 신규 | fr2_xyz | +0.00000% | 0/48 | 0 | 0 |
| 신규 | fr2_desk | +0.00000% | 0/38 | 0 | 0 |


전체 576개 pair·강도 조건에서 C 후보를 최종 선택한 경우는 0회였다. 새 teddy의 k=1에서는 A 후보 보정 두 개 중 하나가 손상됐고 평균 손실은 약 0.00215% 늘었다. 나머지 새 조건에서는 보정하지 않았다. 이 결과는 결합의 추가 성능 이득을 입증하지 않는다.



성능과 별개로, 각각 이득인 두 보정을 단순 합산하면 손상될 수 있는 반례를 테스트로 고정했다. 같은 실제 endpoint를 한 번 선택하는 방식으로 이중 적용을 막았다. 후보가 실패하거나 거절돼도 생성 비용은 지불한다. 시간에는 baseline geometry, schedule 생성, A·C 후보 생성과 최종 선택을 포함했다. 특징 추출·matching cache와 연구용 `recovery_problem`의 사용하지 않는 full-PnP 계산이 포함·제외되는 범위는 summary에 명시했다. 이는 실제 native SLAM 지연 측정이 아니다.

근거는 `slam_reliability/ac_v3.py`, `experiments/run_ac_v3.py`, `results/v3_ac`의 동결 문서·CSV·pose·trace와 `tests/test_ac_v3.py`다.

## 7. 참신성에 대한 재평가

| 후보 주장 | 이번 검증에서의 판단 | 남길 수 있는 연구 질문 |
| --- | --- | --- |
| 원점 투영 자체가 새 robust 보정이다 | 표준 볼록 최적화 구조의 적용 | 실제 선택 조건부 집합과 유한 pose action의 연결을 어떻게 검증할 것인가 |
| Direct ridge가 two-value ridge보다 새롭다 | 같은 fitting operator이면 정확히 등가 | 공유 budget·causal wait와 비선형 추정의 유한 자료 효과가 실제 정책에 남는가 |
| Huber direct가 더 우수하다 | 통제 matched 구간이 0 포함, 실영상은 보류 | 효과가 희소한 실영상에서 선택 시점과 추정 편향을 어떻게 평가할 것인가 |
| Direct functional이 full-rank 추정을 개선한다 | 기존 zero-offset robust와 정확히 동일 | 부분 식별 target과 physical-L 불확실성에서 어떤 행동만 정당화되는가 |
| Loading robust가 자세를 보증한다 | 주어진 선형 target의 보수적 상한 | 모형 오지정의 비용과 hard inlier 선택을 포함한 행동 검증을 어떻게 연결할 것인가 |
| A+C를 합치면 성능이 더 좋아진다 | 추가 이득 미입증 | 같은 baseline에서 실패·비용·참조 불확실성을 함께 다루는 정책이 어떤 조건에서 유용한가 |

현재 연구의 색깔을 붙일 위치는 성능 숫자를 계속 올리는 데 한정되지 않는다. 무엇이 식별되는지, 어떠한 reference 가정 아래서 gain을 말할 수 있는지, 실제 실행한 개입의 비용과 손상을 어떻게 검증하는지에 일관된 문제 설정을 둘 수 있다. 다만 이 방향이 논문으로 충분하다는 판단에는 강한 비교 방법을 넘어서는 재현 가능한 결과 또는 새롭고 유용한 이론적 구분이 더 필요하다.

이번 선행연구 비교는 위에 인용한 구체적 구성과의 경계 확인이다. 전체 최신 문헌에 대한 체계적 최초성 인증은 아니다. [Learn then Test](https://arxiv.org/abs/2110.01052)와 [conformal prediction 개요](https://arxiv.org/abs/2107.07511) 같은 일반 위험 검증 틀의 보장을, 이번 소수의 이미 관찰한 개발 기록과 선택된 보정에 그대로 옮기지 않았다.

## 8. 실행 중 수정, 원래 버전과 검증

사용 가능한 기존 구성은 유지했고 아래처럼 구체적 문제에 대응한 수정만 추가했다. 모든 모델과 정책을 실험 결과에 맞춰 다시 선택한 것은 아니다.

| 원래 상태 | 확인한 문제 | 수정·처리 | 보존한 근거 |
| --- | --- | --- | --- |
| B direct ridge를 별도 추정기로 비교 | 선형 연산자 등가 | Ridge 대조군 유지, matched Huber 비교 추가 | B design changes와 ridge_equivalence.json |
| 기존 reference loader | 상충 중복 timestamp에서 Slerp 중단 | 원본 보존, 모호한 보간과 긴 gap 평가 제외 | v3_before_reference_fix와 v3_reference_amendment.json |
| A 최초 endpoint API | malformed rotation이 조용히 정규화될 가능성 | SO(3)·homogeneous row 명시 검사 | source_before_contract_review |
| A 첫 timing 집계 | primary에 secondary 시간을 복사 | primary 개별 측정, 미측정 값 null | source_before_timing_review와 22,803행 동일성 검사 |
| A+C 첫 집계 | schedule·standalone endpoint 시간이 누락 | 실제 stage를 추가해 재실행 | before_timing_and_contract_review |
| A+C 빈 집합 분기 | invalid baseline을 none으로 반환 가능 | 빈 집합에서도 baseline 유효성 검사 | 초기 source와 반례, 수정 테스트 |
| 루트 pytest 자동 수집 | 보존한 과거 테스트와 현재 테스트 모듈 이름 충돌 | 활성 tests 경로 명시, 새 pytest.ini로 기본 수집도 같은 범위로 제한 | full_tests_initial_collection_error.txt |

A+C는 수정 전후 기존 1,440행과 신규 1,440행의 결과 필드 변경이 0이고, pose·action 배열이 정확히 같았다. 시간만 다시 측정했다. 이전 결과와 수정본 모두 패키지에 있다. B의 v2 재생에서는 U·keyframe 수는 일치했고 일부 RMSE는 약 5.7×10⁻¹⁰의 부동소수 차이를 보였다. 완전한 비트 동일성으로 표현하지 않고 실제 차이와 수치 허용치를 기록했다.

종합 보고서 자체의 검토 전 원문도 `notes/SLAM_ABC_v3_Analysis_Before_Review_KO.md`에 보존했다. B 재생 안내, A 선택 조건, C 손상률 분모·강한 비교군·oracle 범위 등을 수정한 이유는 `notes/V3_report_review_changes_KO.md`에 정리했다. 최종본과 검토 전 원문을 각각 제공한다.



독립 재집계의 1289개 검사가 통과했고 실패는 0이다. 검사 수는 수치·입력·집계 계약의 수이며 독립 환경 실험 수가 아니다. 활성 전체 테스트는 136개가 통과했고, 외부 anyio pytest plugin의 향후 API 변경 경고 1개가 있었다. 상세 결과는 `results/v3_audits/full_tests.txt`에 있다. 원시 gain·손실 감소율·위해·결측 분모, 실제 예산 차감, U/Q/F/M의 프레임 적분, C 영점 동일성·다른 physical schedule, A+C 모든 후보 비용을 재검산했다.



별도 검토자는 A+C의 좌표·공통 baseline, B의 causal wait와 실패 streak 계승, C의 KH=L·KN=0·loading 상한·실제 schedule을 교차 검토했다. C 저장 연산자의 최대 signal residual은 약 7.44×10⁻¹⁴, nuisance residual은 2.41×10⁻¹⁴였다. 샘플링한 loading 경계방향의 PSD 검사는 수치오차 수준의 잔차였으며 유한 샘플 검사를 수학적 전칭 증명의 대체물로 삼지 않았다. 검토 기록은 `notes/A_v3_cross_review.md`, `notes/B_v3_cross_review_C.md`, `notes/V3_claim_review_KO.md`에 있다.

## 9. 결과를 바탕으로 한 다음 결정

A는 최종 endpoint 하한과 무경계 방향 처리 구현을 유지한다. 다음 병목은 optimizer의 복잡도가 아니라 행동을 선택한 조건에서 경험적 오차 집합이 성립하는지다. 서로 다른 실제 기록·조건에서 reference 불확실성을 확보하고, 개발·선택·평가를 분리한 자료로 보정 시 포함과 손상을 직접 검증해야 한다. q를 키워 전부 보류한 결과를 정확한 보정 성공으로 세지 않는다.

B는 같은 상태의 full-horizon 분기, 실제 예산 차감과 strictly future teacher를 유지한다. 실영상의 양·음·실패 효과가 충분한 여러 recording의 학습 자료가 먼저 필요하다. 같은 허용 예산 비교에 더해 실현된 추가 삽입 수가 같은 정책도 비교해야 한다. 현재의 전부 보류 결과에서 여러 번의 학습 개입이나 비동기 queue로 확장하면 추정 문제와 검증 문제가 함께 커진다.

C는 명시적 physical-ID sampler와 영점 구조, 식별성 검사를 유지한다. 알려진 추가 성분과 통제 생성 label을 넘어 자연 오염에서 관측 가능한 식별 조건이 무엇인지가 우선이다. Loading uncertainty를 넓히는 것의 분산 비용과 δ=0 경계의 보수성도 함께 평가한다. Fixed-mask 진단은 useful mechanism evidence이지만 실제 PnP·trajectory 성능을 대신하지 않는다.

A+C는 공통 기준 자세와 단일 선택 계약을 유지하되 현재 결과로 deployment를 확대하지 않는다. C 후보가 실제로 선택되어 이득을 낼 수 있는지, 그 순간의 A 집합이 유효한지, 생성 비용까지 포함해 단독 방법보다 나은지를 새로운 분리 평가로 확인할 필요가 있다. 이번 결과를 본 이후 설계한 개선은 이번 새 기록을 다시 blind test로 사용하지 않아야 한다.

이 결정은 완성된 실험에서 얻은 개발 우선순위다. 아직 실행하지 않은 native SLAM 통합이나 새 데이터 수집을 완료한 일처럼 포함하지 않았다.

## 10. 재현과 증거 위치

실행 환경은 Python 3.12.14, NumPy 2.3.5, SciPy 1.17.0, opencv-python-headless 4.13.0.92다. Exact package versions와 core 해시는 `provenance/v3_environment.json`에 있다. 필요한 활성 테스트와 saved-result audit 명령은 다음과 같다.

```bash
export OPENBLAS_NUM_THREADS=1
export OMP_NUM_THREADS=1
python3 -m pytest -q tests
python3 scripts/audit_v3.py
```

구성 요소 재생은 `README_V3.md`의 명령을 사용한다. A·A+C는 지정 결과 파일의 timing을 새로 저장하므로 원래 실행 결과를 보존하려면 전체 작업본을 복사해 실행한다. B는 기존 fit·평가 결과가 있으면 덮어쓰기를 거부한다. `scripts/prepare_b_v3_replay.py --output results/v3_b_replay`로 같은 동결 모델과 protocol만 새 출력 경로에 준비한 뒤, B 실행기에 해당 `--output`을 지정한다. C는 완료 signature가 일치할 때만 기존 record 결과를 재사용한다.

| 판단 또는 수치 | 1차 증거 |
| --- | --- |
| v2 398개 파일 보존 | provenance/v3_baseline_sha256.json, results/v3_audits/independent_audit.json |
| 새 자료 선택·결측 | data_v3의 subset_manifest.json, results/v3_shared의 reference audit |
| A 통제·실제 성능과 조건부 포함 | results/v3_a/controlled, results/v3_a/rgbd의 raw CSV·summary·coverage audit |
| B 동일 상태 효과와 전체 정책 | results/v3_b의 paired labels, frozen_pretest, frame·route CSV |
| C 함수 추정·loading·PnP | results/v3_c의 controlled, frozen_models, metrics, poses, schedules, traces |
| C mask·initializer 기전 | results/v3_c/development_fixed_branch_summary.json과 대응 CSV·NPZ |
| A+C 실제 최종 선택 | results/v3_ac의 raw CSV, poses, traces, amendment equivalence |
| 독립 재검산·테스트 | results/v3_audits, 각 구성 요소의 별도 audit |
| 수정 전 내용과 수정 이유 | notes와 각 source_before 또는 before_review 결과 경로 |

재생에 필요한 특징 cache와 correspondence를 포함했다. 원본 전체 RGB/depth archive는 포함하지 않았고, 공식 URL과 해시, 재추출 스크립트를 제공했다. 따라서 cache 이후 estimator 결과를 재생할 수 있으며, 영상 추출 단계부터 다시 확인하려면 공식 원본을 내려받아야 한다. 촬영 조건과 자료 구성은 [TUM 공식 dataset 페이지](https://cvg.cit.tum.de/data/datasets/rgbd-dataset/download)를 참고하면 된다.

