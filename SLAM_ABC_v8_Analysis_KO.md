# SLAM A·B·C v8 실행, 검증, Go/No-go 종합 분석

작성일: 2026년 11월 27일, America/New_York

## 1. 실행 목적

v8의 목적은 v7에서 확인한 dual-mode 방법을 더 튜닝하는 것이 아니라 다음 절차를 실제로 수행하는 것이었다.

1. Balanced, Gain-oriented, Conservative 정책을 변경 불가능한 형태로 동결한다.
2. 신규 독립 RGB-D 기록 확보를 시도하고, 기존 기록을 blind test로 재사용하지 않는다.
3. 기존 6개 개발 기록에서 policy regression과 seed·sampler 이동 스트레스 테스트를 수행한다.
4. 저비용 Pre-gate를 기록 단위 중첩 검증으로 다시 평가한다.
5. short-horizon teacher를 독립 재생해 label 무결성을 검사한다.
6. B에서 미래 episode 길이를 사용하는 특징이 제거됐는지 확인한다.
7. Blind와 Pre-gate Go 조건이 충족될 때만 native local BA 단계로 진행한다.
8. 모든 결정과 중단 사유를 기계 판독 가능한 결과로 남긴다.

## 2. 최종 판정

| 항목 | 결과 | 판정 |
| --- | ---: | --- |
| v7 회귀 감사 | 40/40 통과 | v7 결과 보존 |
| 전체 테스트 | 95개 통과 | 구현 계약 통과 |
| v8 독립 감사 | 43/43 통과 | 결과 재집계 통과 |
| 신규 독립 기록 확보 | 0/10 | Blind test 불가 |
| Balanced 비정규 seed·sampler pair gain | 22.72% | canonical 22.58%와 유사 |
| Balanced 비정규 seed·sampler pair harm | 23.60% | canonical 23.68%와 유사 |
| Nested Pre-gate 계산 감소 | 45.66% | 목표 50% 미달 |
| Nested Pre-gate pair gain 유지 | 91.44% | 목표 95% 미달 |
| Nested Pre-gate translation 유지 | 94.89% | 목표 95% 미달 |
| Nested Pre-gate rotation 유지 | 95.82% | 목표 통과 |
| Teacher 재생 감사 | 1,197개 window, mismatch 0 | 통과 |
| B 배포 특징 계약 | 6/6 통과 | 미래 episode 특징 제거 확인 |
| Native local BA | 미진행 | 사전 No-go 적용 |

v8에서는 새 성능 주장을 만들지 않았다. 가장 중요한 결론은 다음과 같다.

> Balanced dual-mode의 stochastic seed·sampler 안정성은 확인됐지만, 신규 독립 기록이 없고 nested Pre-gate가 계산 감소, pair gain 유지, translation 유지 기준을 동시에 통과하지 못했으므로 native local BA와 full SLAM 통합을 진행하지 않았다.

이는 작업 누락이 아니라 사전에 정의한 Go/No-go 규칙의 적용 결과다.

## 3. 정책 동결

### 3.1 Balanced primary

| 설정 | 값 |
| --- | ---: |
| Translation disagreement | 7.0 mm 이하 |
| Rotation disagreement | 0.262° 이하 |
| Temporal cosine | 0.9 이상 |
| Full 진입 | 3 frame 연속 |
| Half 복귀 | 2 frame 연속 |
| EMA beta | 0.8 |
| Policy SHA-256 | `ab1de8c992a2748bc733fece89f6fb260873729ed1a7fe6b0ef614ca4b12368f` |

### 3.2 Secondary profiles

| 정책 | Translation | Rotation | Cosine | 역할 |
| --- | ---: | ---: | ---: | --- |
| Conservative | 10.3 mm | 0.218° | 0.0 | 신뢰성 민감도 |
| Gain-oriented | 7.0 mm | 0.287° | 0.0 | 성능 민감도 |

Blind 결과를 보고 primary를 변경하지 않도록 threshold와 source hash를 `protocol_v8.json`과 `results/v8_protocol/frozen_policy_receipt.json`에 고정했다.

## 4. 신규 데이터 확보 결과

공식 TUM RGB-D 경로의 10개 미사용 후보에 대해 DNS와 byte-range probe를 시도했다.

대상에는 Freiburg1 floor·360·room, Freiburg2 large-no-loop·pioneer-slam, Freiburg3 long-office·sitting-static·walking-xyz·texture variants가 포함됐다.

모든 요청은 현재 실행 환경에서 다음 오류로 종료됐다.

```text
[Errno -3] Temporary failure in name resolution
```

결과:

| 항목 | 값 |
| --- | ---: |
| 시도한 기록 | 10 |
| Probe 성공 | 0 |
| 다운로드 완료 | 0 |
| Blind 준비 여부 | false |

기존 desk2, room, plant, fr1_teddy, fr2_xyz, fr2_desk를 새 blind 기록으로 재명명하지 않았다. 실패 URL, 예외 유형, 실행 시간은 `results/v8_data/external_data_attempt.json`에 보존했다.

## 5. Frozen profile 회귀와 stochastic stress test

### 5.1 평가 구조

기존 6개 개발 기록에서 다음을 구분했다.

1. Canonical condition: label seed 11, sampler 101
2. Stochastic holdout: 나머지 5개 label-seed·sampler 조합

이 holdout은 환경 일반화가 아니다. 같은 physical pair에서 correction label과 RANSAC schedule 변동에 대한 스트레스 테스트다.

### 5.2 주요 결과

| 방법 | 조건 | Pair gain | Worst record | Pair harm | Severe | Translation drift 감소 | Rotation drift 감소 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Balanced | Canonical | 22.58% | 5.97% | 23.68% | 0 | 55.92% | 64.26% |
| Balanced | Stochastic holdout | 22.72% | 6.97% | 23.60% | 0.0139% | 55.71% | 63.26% |
| Gain | Canonical | 24.41% | 11.31% | 25.76% | 0 | 65.50% | 74.56% |
| Gain | Stochastic holdout | 23.39% | 8.27% | 25.34% | 0.0837% | 69.45% | 75.79% |
| Full | Canonical | 21.77% | 4.97% | 27.82% | 0.427% | 69.79% | 79.98% |
| Full | Stochastic holdout | 18.62% | -1.33% | 27.94% | 0.617% | 74.09% | 78.84% |
| Half | Canonical | 18.95% | 5.34% | 21.43% | 0 | 40.54% | 46.17% |
| Half | Stochastic holdout | 18.01% | 6.40% | 21.67% | 0.0139% | 37.52% | 44.83% |

### 5.3 해석

Balanced는 canonical과 stochastic holdout 사이에서 pair gain이 +0.13%p, harm이 -0.08%p만 변했다. Gain과 Full보다 stochastic schedule에 대한 평균 안정성이 높았다.

Full은 stochastic holdout에서 worst-record pair gain이 -1.33%로 반전됐다. Dual-mode가 Full 단독보다 기록 이동과 sampler 변동에 강한 이유를 다시 확인했다.

다만 Balanced에서도 stochastic holdout의 severe 비율이 정확히 0은 아니었다. 따라서 이 결과를 안전 보장으로 표현하지 않는다.

## 6. Nested record-LORO Pre-gate 재평가

### 6.1 변경점

v7 Pre-gate에 다음 deployable temporal 특징을 추가했다.

1. Baseline·Half inlier의 이전 값과 변화량
2. Baseline reprojection RMSE의 이전 값과 3-frame 평균
3. Correction magnitude의 이전 값과 추세
4. Baseline-to-Half pose 변화의 이전 값과 추세
5. Depth variation과 image spread의 과거 평균
6. 시작 이후 pair index의 log 값

제외한 값:

1. Remaining episode fraction
2. Reference pose
3. 미래 termination
4. 미래 loss
5. 미래 mode

Outer held-out 기록은 model, threshold, sentinel 선택에 사용하지 않았다. Inner record-LORO에서 설정을 선택한 뒤 outer recording에 평가했다.

### 6.2 전체 결과

| 지표 | 결과 | 목표 | 판정 |
| --- | ---: | ---: | --- |
| Full 계산 감소 | 45.66% | 50% 이상 | 실패 |
| Mode agreement | 94.76% | 90% 이상 | 통과 |
| Pair gain 유지 | 91.44% | 95% 이상 | 실패 |
| Translation drift 유지 | 94.89% | 95% 이상 | 실패 |
| Rotation drift 유지 | 95.82% | 95% 이상 | 통과 |
| Severe pair harm | 0 | 0 | 통과 |

### 6.3 기록별 결과

| 기록 | 계산 감소 | Mode agreement | Pair 유지 | Translation 유지 | Rotation 유지 |
| --- | ---: | ---: | ---: | ---: | ---: |
| desk2 | 87.79% | 91.55% | 89.75% | 92.89% | 93.40% |
| room | 34.31% | 97.91% | 100.30% | 97.48% | 99.81% |
| plant | 92.89% | 79.92% | 58.81% | 80.19% | 82.90% |
| fr1_teddy | 59.00% | 99.16% | 99.78% | 98.78% | 98.81% |
| fr2_xyz | 0% | 100% | 100% | 100% | 100% |
| fr2_desk | 0% | 100% | 100% | 100% | 100% |

Plant에서 Pre-gate가 Full 계산의 92.9%를 줄이면서 Balanced의 유용한 Full mode도 지나치게 제거했다. Pair gain 유지가 58.8%로 떨어졌고 trajectory 유지도 약 80% 수준이었다.

따라서 평균 mode agreement 94.8%만으로 Pre-gate를 승인할 수 없다. 드문 Full mode가 중요한 기록에서는 작은 분류 오류가 큰 trajectory 손실로 이어진다.

### 6.4 판정

Pre-gate는 계산 절감과 평균 fidelity의 일부를 달성했으나 사전 Go 기준을 통과하지 못했다. v8에서는 post-gate dual-mode를 유지하고 Pre-gate를 배포하지 않는다.

## 7. Short-horizon teacher 무결성

저장된 teacher label은 총 9,233개다.

감사 내용:

1. Key 중복 없음
2. Mode string 길이와 horizon 일치
3. First mode와 mode string 첫 문자 일치
4. H/F 외 mode 없음
5. Objective finite
6. 6개 sequence 모두 존재
7. H=3·5는 매 7번째 window exact replay
8. H=10은 매 23번째 window beam replay

재생한 window:

| 항목 | 결과 |
| --- | ---: |
| 재생 window | 1,197 |
| Mode mismatch | 0 |
| Objective mismatch | 0 |
| 감사 check | 8/8 통과 |

Teacher는 offline future-reference label이며 online 성능 결과가 아니다. 그러나 v8 이후 mode-scheduler 연구에 사용할 label pipeline의 결정성과 무결성은 확인됐다.

## 8. B 계약 재검토

### 8.1 배포 가능 특징

B v7 모델 특징에서 `remaining_episode_fraction`이 제거됐음을 source와 completion metadata 양쪽에서 확인했다.

미래 종료 시각, reference pose, 미래 loss, 미래 mode를 입력으로 사용하지 않는다.

### 8.2 회고 whole-route 결과

Hurdle policy의 6개 기록 합계 qualified-time gain은 2.899초였다.

| 진단 | 값 |
| --- | ---: |
| 양수 기록 | 4 |
| 음수 기록 | 0 |
| Failure 증가 | 0 |
| Teddy gain | 1.899초 |
| Teddy의 전체 gain 기여 | 65.5% |

Gain policy와 Gain+Wait policy의 선택이 정확히 같았다. 현재 wait head는 행동을 바꾸지 못했다.

따라서 B는 다음 상태다.

1. 미래 episode 특징 제거로 배포 계약은 개선됐다.
2. 결과가 Teddy 한 기록에 크게 의존한다.
3. Wait 모델의 추가 기여는 없다.
4. Freiburg2 두 기록은 120-frame 제한이다.
5. 독립 일반화와 비동기 map update 비용은 검증되지 않았다.

B는 성능 모듈로 승격하지 않고 paired-data collection과 audit layer로 유지한다.

## 9. Native local BA Go/No-go

### 9.1 구현한 계약

1. N/H/F mode metadata
2. One-shot corrected observation
3. BA에서 corrected observation을 그대로 사용
4. Double correction 방지 검사
5. Blind, Balanced, Pre-gate의 세 조건을 요구하는 readiness receipt

### 9.2 Go 결과

| 조건 | 상태 |
| --- | --- |
| 신규 blind 기록 확보 | 실패 |
| Balanced blind Go 통과 | 평가 불가 |
| Pre-gate 50% 계산 감소 | 실패, 45.66% |
| Local BA Go | false |

따라서 다음 작업은 수행하지 않았다.

1. Native ORB-SLAM3 통합
2. Local BA 성능 실험
3. Loop closure
4. IMU
5. 비동기 mapping queue

이는 사전 기준을 무시하고 개발 기록에 과적합하는 것을 방지한 결정이다.

## 10. 테스트와 감사

| 항목 | 결과 |
| --- | ---: |
| 전체 pytest | 95개 통과 |
| v7 회귀 감사 | 40/40 통과 |
| v8 독립 감사 | 43/43 통과 |
| Teacher replay | 1,197개, mismatch 0 |
| Frozen source hash | 10개 |

v8 감사에는 protocol, 외부 데이터 시도, profile row 수, seed/sampler group, Pre-gate 재집계, teacher, B, native No-go, source hash 검사가 포함된다.

## 11. v8에서 확인된 새로운 사실

### 11.1 Balanced는 stochastic scheduler 변화에 비교적 안정적이다

Canonical pair gain 22.58%와 stochastic holdout 22.72%가 거의 같았다. Full은 같은 조건에서 21.77%에서 18.62%로 감소하고 worst-record가 음수로 반전됐다.

### 11.2 Pre-gate의 평균 분류 정확도보다 rare-mode fidelity가 중요하다

Plant의 mode agreement는 79.9%였고 pair gain 유지가 58.8%였다. 다른 기록의 높은 agreement가 이 손실을 평균에서 가렸다.

### 11.3 계산 절감 목표와 신뢰성 목표가 동시에 충족되지 않았다

Nested selection이 평균 45.7%의 계산을 줄였지만 pair와 translation fidelity를 95% 이상 유지하지 못했다.

### 11.4 B의 wait 모델은 현재 중복이다

Gain과 Gain+Wait의 행동이 동일했다. 추가 구조가 실제 의사결정에 영향을 주지 않는다는 음의 결과를 보존한다.

## 12. 주장 가능 범위

### 가능한 주장

> 기존 6개 개발 기록에서 Balanced dual-mode는 noncanonical correction seed와 RANSAC sampler schedule에서도 평균 pair gain과 harm을 거의 유지했다.

> Deployable temporal feature를 추가한 nested record-LORO Pre-gate는 mode agreement 약 94.8%와 Full 계산 감소 약 45.7%를 얻었지만 pair gain과 translation fidelity의 사전 기준을 통과하지 못했다.

> v8은 독립 blind 기록을 확보하지 못한 상태에서 기존 기록을 blind로 재사용하지 않았고, native local BA 확장을 사전 No-go 규칙에 따라 중단했다.

### 불가능한 주장

1. Balanced가 새 환경에서 일반화한다.
2. Pre-gate가 배포 준비됐다.
3. Native ORB-SLAM3보다 우수하다.
4. Natural feature bias를 보정한다.
5. B learned scheduler가 실제 비동기 keyframe scheduling을 개선한다.

## 13. 최종 연구 판단

v8은 새 최고 성능 수치를 만들기 위한 버전이 아니었다. v7의 회고 후보를 독립 검증으로 넘기기 위한 실행 계약을 실제로 적용한 버전이다.

그 결과:

1. Balanced 정책의 stochastic stress 안정성은 확인됐다.
2. Short-horizon teacher pipeline의 무결성은 확인됐다.
3. Pre-gate는 계산 감소, pair fidelity, translation fidelity를 동시에 만족하지 못했다.
4. 신규 blind 기록이 없어 일반화 검증은 수행할 수 없었다.
5. Native local BA는 Go 조건을 통과하지 못해 진행하지 않았다.

따라서 현재 최종 상태는 다음과 같다.

| 구성 | 상태 |
| --- | --- |
| Balanced post-gate | 동결된 reliability-first primary |
| Gain-oriented | 동결된 performance sensitivity |
| Conservative | 동결된 reliability sensitivity |
| Pre-gate | 연구 후보, No-go |
| A selector | Audit layer |
| B scheduler | Paired-data layer |
| Local BA | Interface 계약만 구현, 성능 실험 No-go |
| Blind generalization | 미검증 |

다음 실험의 유일한 정당한 진입점은 실제로 사용하지 않은 독립 RGB-D 기록을 확보하는 것이다. 새로운 기록이 확보되기 전에는 threshold, profile, teacher objective를 더 변경하지 않는다.
