# SLAM A·B·C v7 구현·실험 종합 분석

작성일: 2026년 11월 27일, America/New_York

> **최종 검토에서 명확히 한 범위**
>
> - `Gain-oriented`는 기존 6개 회고 기록에서 가장 강한 성능 후보이고, 향후 blind 평가의 reliability-first primary는 사전 계약대로 `Balanced`다.
> - Pre-gate는 post-gate 성능의 약 95%를 유지했지만 Full 계산 감소가 약 40%로 사전 목표 50%에 미달해 조건부 후보로만 남긴다.
> - B의 +0.483초는 미래 episode 길이 feature를 제거한 뒤 같은 기록에서 얻은 회고적 LORO 결과이며, Freiburg2 두 기록은 120프레임으로 제한됐다.
> - 새 독립 기록을 확보하지 못했으므로 local BA, loop closure, native ORB-SLAM3 통합은 사전 No-go 조건에 따라 실행하지 않았다.

## 1. 목적과 결론

v7은 v6에서 드러난 pairwise 안정성과 누적 trajectory drift의 충돌을 직접 다루기 위해 다음을 구현했다.

1. baseline, half-hysteresis, full-corrected endpoint의 공통 pair cache
2. Half/Full endpoint disagreement와 시간적 지속성을 사용하는 dual-mode 정책
3. H=3·5 exact, H=10 beam short-horizon teacher
4. Full endpoint 계산을 줄이기 위한 저비용 pre-gate
5. 미래 episode 길이 feature를 제거한 B whole-route 정책 재평가
6. H=5 teacher를 사용하는 dense Half/Full mode scheduler
7. 기록 단위 A 후보 감사
8. trajectory frame-level 원시 결과 재생성 및 중복 저장 버그 수정

기존 v3 전체 패키지에 v5, v6 패치를 순서대로 적용한 뒤 작업했다. 변경 전 테스트 143개와 v6 감사 180개를 재현했으며, v7 완료 후 전체 테스트 153개와 v7 감사 40개가 모두 통과했다.

### 최종 판정

| 방향 | 핵심 결과 | 판정 |
| --- | --- | --- |
| C dual-mode | Gain-oriented 정책은 평균 pair gain 23.54%, worst-record 8.71%, translation drift 68.81%, rotation drift 75.47% | 가장 강한 회고 후보. Blind 검증 전 동결 후보 |
| C balanced | Pair gain 22.72%, harm 20.96%, full 계산 37.9% | Reliability 우선 primary 후보 |
| Pre-gate | Logistic threshold 0.3, sentinel 5가 mode 일치 95.3%, pair gain 21.75%, translation drift 53.18%, rotation drift 61.85% | 성능 유지 약 95%, full 계산 감소 약 40%로 조건부 통과 |
| Short-horizon teacher | H=5 balanced Full 선택률이 기록별 43%~78% | 상태 의존 모드 선택 여지 확인 |
| B feature fix | `remaining_episode_fraction` 제거 후 hurdle whole-route 평균 +0.483초 | 기존 음의 결과의 주요 원인 수정, 여전히 회고 결과 |
| B mode scheduler | Logistic temporal pair gain 22.27%, drift 55.92%/62.62%, severe 0.035% | 단순 dual-mode gain 후보보다 낮음 |
| A selector | 모든 record rule이 gain-oriented 고정 정책으로 수렴 | 별도 학습 selector의 추가 가치 없음 |
| Native 통합 | 미실행 | 새 blind 기록과 pre-gate 계산조건 미충족으로 No-go |

v7은 새 blind test가 아니다. 6개 기록 모두 v3-v6에서 관찰됐다. 외부 TUM sequence 다운로드를 공식·webshare URL에서 시도했지만 실행 환경의 DNS/download 제한으로 실패했다. 관찰된 기록을 blind data로 재명명하지 않았다.

## 2. 공통 pair cache와 trajectory 복원

### 2.1 공통 cache

각 sequence, label seed, sampler seed, physical pair에 대해 다음을 동일 계약으로 저장했다.

- no-correction baseline pose
- half-strength 3px/4px hysteresis pose
- full corrected RANSAC pose
- reference relative pose
- inlier 수·mask overlap·hypothesis ID
- correction magnitude
- depth·image geometry
- baseline/half/full 실행시간
- baseline-to-half, baseline-to-full, half-to-full endpoint difference

결과:

- 6개 기록
- 3개 label seed
- 2개 sampler seed
- desk2 213 pair, 나머지 기록 각 239 pair
- pair cache 약 11MB

### 2.2 trajectory frame 오류 수정

v6의 frame 저장은 `frame_rows.extend(frames)`가 frame 반복 안에 있어 대량 중복을 만들고 plant만 남는 문제가 있었다. v7은 반복 밖에서 한 번만 append하도록 수정했다.

재생성 결과:

- 6개 sequence
- 6개 method
- 3 label seed × 2 sampler
- 216 run group
- 48,816 frame row
- 완전 중복 행 0개
- 예상 run group과 실제 run group 일치

따라서 v7의 frame-level trajectory 결과는 temporal teacher와 mode-policy 분석에 사용할 수 있다.

## 3. C: Temporal disagreement dual-mode

### 3.1 정책

Half pose를 \(T_t^H\), full corrected pose를 \(T_t^F\)라 두었다.

\[
\Delta \xi_t=\operatorname{Log}[(T_t^H)^{-1}T_t^F].
\]

정책은 translation disagreement, rotation disagreement, 최근 disagreement EMA와의 cosine을 사용한다. Half에서 Full로 들어가기 위해 조건이 3 frame 연속 유지되어야 하고, Full에서 Half로 나가기 위해 2 frame 연속 불충족해야 한다.

| Profile | Translation | Rotation | Cosine |
| --- | ---: | ---: | ---: |
| Conservative | 10.3mm | 0.218° | 0.0 |
| Balanced | 7.0mm | 0.262° | 0.9 |
| Gain-oriented | 7.0mm | 0.287° | 0.0 |

이 threshold는 기존 6개 기록 분석에서 도출된 개발값이며, 새 recording에 대한 일반값이 아니다.

### 3.2 Pairwise 결과

| 방법 | 평균 gain | 중앙값 | Worst record | Pair harm | Severe | Full 비율 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Half | 18.19% | 11.35% | 6.43% | 18.64% | 0 | 0% |
| Full | 19.13% | 6.37% | 0.72% | 26.81% | 0.50% | 100% |
| Conservative | 19.64% | 10.15% | 6.60% | 19.00% | 0 | 16.47% |
| Balanced | 22.72% | 11.57% | 6.97% | 20.96% | 0 | 37.92% |
| Gain-oriented | **23.54%** | **12.50%** | **8.71%** | 23.37% | 0 | 72.26% |

Gain-oriented는 현재 계산한 후보 중 pair gain과 worst-record가 가장 높았다. Harm은 half보다 4.73%p 높지만 full보다 3.44%p 낮고 severe pair는 없었다.

### 3.3 Trajectory 결과

| 방법 | Translation drift 감소 | Worst translation | Rotation drift 감소 | Worst rotation | 평균 switch/run |
| --- | ---: | ---: | ---: | ---: | ---: |
| Half | 38.04% | 23.64% | 45.00% | 32.99% | 0 |
| Full | 73.40% | 54.97% | 78.92% | 48.19% | 0 |
| Conservative | 46.26% | 28.23% | 52.31% | 36.79% | 9.58 |
| Balanced | 55.76% | 24.68% | 63.37% | 35.90% | 10.11 |
| Gain-oriented | **68.81%** | **52.27%** | **75.47%** | **58.76%** | 14.28 |

Gain-oriented는 full의 translation 개선 중 약 93.7%, rotation 개선 중 약 95.6%를 유지했다. 동시에 pairwise worst-record는 full보다 크게 좋았다.

다만 모든 값은 기존 6개 기록의 retrospective 결과다. v7에서 동결한 future primary는 reliability-first Balanced이며 Gain-oriented와 Conservative는 sensitivity profile로 남긴다.

## 4. Short-horizon teacher

Primary teacher는 physical-run 원칙에 따라 label seed 11, sampler 101의 canonical run에서 생성했다. 모든 seed/sampler 반복에 H=10 teacher를 만드는 첫 구현은 두 번의 실행 한도를 넘었고, 반복을 독립 학습 사례로 사용하지 않는 원칙에 맞춰 canonical teacher로 계약을 변경했다.

- H=3: exact enumeration, 8 sequence
- H=5: exact enumeration, 32 sequence
- H=10: beam search, width 16
- H=3·5 profile: reliability, balanced, drift
- H=10 profile: balanced
- 전체 label: 9,233개

### H=5 Balanced Full 선택률

| 기록 | Full 선택률 |
| --- | ---: |
| desk2 | 52.4% |
| Teddy | 43.4% |
| fr2_desk | 65.1% |
| fr2_xyz | 77.0% |
| plant | 54.0% |
| room | 51.9% |

이는 하나의 고정 모드보다 상태별 선택 여지가 있음을 보여준다. Teacher는 reference를 사용하는 offline oracle이며 online 정책이 아니다.

## 5. Pre-gate

### 5.1 목적

Dual-mode post-gate는 Half와 Full endpoint를 모두 계산해야 한다. Pre-gate는 Full 계산 여부를 먼저 결정한다. Feature에는 참조·ground truth·전체 episode 남은 길이를 사용하지 않았다.

사용 feature:

- baseline/half inlier 수
- inlier Jaccard
- retained/added/removed inlier
- baseline reprojection RMSE
- half residual p95
- match 수
- depth mean/CV
- image spread
- correction magnitude
- baseline-to-half pose difference

### 5.2 LORO 결과

가장 강한 coarse 후보는 logistic, threshold 0.3이었다.

| Sentinel | Full 계산률 | Mode 일치 | Pair gain | Worst pair | Translation drift | Rotation drift |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 없음 | 53.39% | 94.75% | 21.70% | 5.56% | 52.99% | 61.58% |
| 5 | 59.85% | **95.31%** | **21.75%** | **5.73%** | **53.18%** | **61.85%** |
| 10 | 55.54% | 94.82% | 21.69% | 5.56% | 53.02% | 61.63% |
| 20 | 53.82% | 94.75% | 21.70% | 5.56% | 52.99% | 61.58% |

Sentinel 5 후보는 Balanced post-policy 대비:

- pair gain 약 95.7% 유지
- translation drift 개선 약 95.4% 유지
- rotation drift 개선 약 97.6% 유지
- Full 계산 약 40.1% 감소

사전 목표였던 50% 계산 감소에는 미달했다. 따라서 pre-gate는 조건부 후보이며 native 배포 단계로 진행하지 않는다.

## 6. B feature 계약 수정

기존 B에는 다음 feature가 포함돼 있었다.

\[
\text{remaining episode fraction}=(n-t-1)/(n-1).
\]

Open-ended SLAM에서는 미래 episode 종료 시각을 알 수 없으므로 배포 부적합 feature다. v7에서는 이를 제거했다.

### Whole-route LORO

| 정책 | 행동 기록 | 평균 qualified-time 변화 | 양수 기록 | 음수 기록 | Failure 증가 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Direct gain | 6 | +0.466초 | 4 | 1 | 0 |
| Direct + wait | 6 | +0.466초 | 4 | 1 | 0 |
| Hurdle gain | 5 | **+0.483초** | 4 | 0 | 0 |
| Hurdle + wait | 5 | **+0.483초** | 4 | 0 | 0 |

기존 v6 hurdle whole-route는 -0.083초였다. 배포 부적합 feature 제거 후 회고적 성능이 크게 회복됐다.

기록별 hurdle:

- desk2 +0.100초
- Teddy +1.899초
- plant +0.500초
- room +0.400초
- fr2_desk qualified-time 0, quality 소폭 증가
- fr2_xyz 행동 없음

한계:

- 같은 6개 관찰 기록
- failure-changing label 부족
- fr2 기록은 120프레임
- 실제 비동기 map-update 비용 미포함

따라서 B가 일반화에 성공했다고 주장하지 않는다. 다만 기존 실패 원인에 배포 부적합 feature가 포함됐음은 명확해졌다.

## 7. Dense Half/Full mode scheduler

H=5 balanced teacher를 target으로 logistic와 small HGB를 기록 단위 LORO로 학습했다.

| 모델 | 정책 | Pair gain | Worst pair | Harm | Severe | Translation drift | Rotation drift | Full 비율 | Switch/run |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Logistic | Static | 21.81% | 6.25% | 24.83% | 0.051% | 58.27% | 65.60% | 43.2% | 36.3 |
| Logistic | Temporal | 22.27% | 5.54% | 24.47% | 0.035% | 55.92% | 62.62% | 39.1% | 6.7 |
| HGB | Static | 21.70% | 3.23% | 25.99% | 0.225% | 66.49% | 75.27% | 66.8% | 62.7 |
| HGB | Temporal | 20.61% | 1.90% | 27.35% | 0.388% | 66.55% | 74.95% | 73.7% | 10.3 |

모델 기반 scheduler는 teacher의 장기 drift를 일부 학습했지만 Gain-oriented dual-mode의 평균, worst-record, severe-harm 절충을 넘지 못했다. 따라서 B를 C mode scheduler로 즉시 채택하지 않는다.

## 8. A 기록 단위 감사

후보:

- Half
- Full
- Conservative/Balanced/Gain dual-mode
- Pre-gate

Mean, worst-record, reliability utility 모두 Gain-oriented 고정 정책을 선택했다. 별도 record selector가 새로운 결정을 만들지 못했다.

| 규칙 | Pair gain | Worst pair | Harm | Translation drift | Rotation drift |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fixed gain | 23.54% | 8.71% | 23.37% | 68.81% | 75.47% |
| Mean | 23.54% | 8.71% | 23.37% | 68.81% | 75.47% |
| Worst | 23.54% | 8.71% | 23.37% | 68.81% | 75.47% |
| Reliability | 23.54% | 8.71% | 23.37% | 68.81% | 75.47% |

독립 recording 수가 늘기 전까지 A는 audit layer로 유지한다.

## 9. 통계적 범위와 외부 데이터

### 9.1 독립 단위

- 독립 recording: 6개
- label seed와 sampler 반복은 독립 환경이 아님
- teacher는 canonical run
- 모든 성능 결과는 retrospective

### 9.2 외부 데이터 시도

다음 공식 URL을 시도했다.

- TUM freiburg3 long office household
- TUM webshare mirror
- TUM freiburg3 no-structure/no-texture validation

실행 환경에서 DNS resolution 또는 download failure가 발생했다. 따라서 새 calibration 4개와 blind 6개를 확보하지 못했다.

### 9.3 Native 통합 No-go

초기 설계의 Go 조건:

1. 새 독립 기록 확보
2. Balanced dual-mode의 blind 성능 확인
3. Pre-gate Full 계산 50% 이상 감소
4. post-gate 성능 95% 이상 유지

v7은 3번을 충족하지 못했고 1·2번을 실행할 자료를 확보하지 못했다. 따라서 local BA, loop closure, native ORB-SLAM3 통합은 진행하지 않았다. 이는 작업 미완료가 아니라 사전 중단 기준 적용이다.

## 10. 재현성과 검증

- v3+v5+v6 baseline 테스트: 143개 통과
- v6 baseline 감사: 180개 통과
- v7 최종 테스트: 153개 통과
- v7 감사: 40개 통과, 실패 0
- 새 source hash: 11개
- trajectory duplicate: 0
- trajectory run group: 216/216
- teacher mode length 계약 통과
- B 미래 episode feature 제거 계약 통과

## 11. 최종 연구 판단

### 확보한 성과

1. Half/Full endpoint disagreement와 시간적 mode hysteresis가 pairwise reliability와 trajectory drift 사이에 더 좋은 Pareto 후보를 만들었다.
2. Gain-oriented dual-mode는 half보다 pair gain +5.35%p, translation drift +30.77%p, rotation drift +30.47%p 높았다.
3. Full과 비교해 pairwise worst-record와 harm을 개선하면서 trajectory 이득의 대부분을 유지했다.
4. Short-horizon teacher는 기록별로 서로 다른 Full 사용률을 보이며 상태 의존 정책의 필요성을 확인했다.
5. Pre-gate는 Full 계산을 약 40% 줄이며 post-gate 성능 약 95%를 유지했다.
6. B의 미래 종료 시각 feature를 제거해 whole-route 성능이 회복됐다.

### 확보하지 못한 주장

1. 새 환경 일반화
2. 자연 feature bias 보정
3. Full native SLAM 우위
4. 선택적 안전 보장
5. 실시간 latency 우위
6. B learned scheduler의 일반적 성능 향상

### 현재 동결할 후보

- Future blind primary: Balanced dual-mode
- Sensitivity: Conservative, Gain-oriented
- Cheap pre-gate candidate: Logistic threshold 0.3, sentinel 5
- Baseline reliability fallback: Fixed hysteresis half

### 다음 Go 조건

새 독립 기록에서 다음을 모두 확인해야 한다.

1. Balanced가 모든 기록에서 no-correction 대비 비악화
2. Half보다 기록 평균 pair gain +2%p 이상
3. Harm 증가 3%p 이하
4. Severe harm 0
5. Full trajectory 이득의 80% 이상 유지
6. Pre-gate 계산 감소 50% 이상
7. Legacy contrast와 compute-matched RANSAC 대비 우위

## 12. 최종 결론

v7은 기존 scale·soft·replay 방식과 record selector를 확대하지 않고, Half와 Full endpoint의 disagreement와 시간적 지속성을 직접 사용했다. 같은 6개 회고 기록에서 Gain-oriented dual-mode는 pair gain, worst-record, trajectory drift를 동시에 개선한 가장 강한 후보였다. Balanced는 더 낮은 harm과 계산량을 위한 reliability-first primary다.

그러나 새 blind recording을 확보하지 못했고 pre-gate가 계산감소 목표를 완전히 충족하지 못했다. 따라서 v7은 다음 독립 평가에 올릴 동결 후보와 완전한 실험·재현 계약을 만든 단계이며, native SLAM 성능 우위를 입증한 단계는 아니다.
