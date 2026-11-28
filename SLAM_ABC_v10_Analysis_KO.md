# SLAM-ABC v10 표준 Baseline 및 독립 Blind 평가 종합 분석

작성일: 2026-11-28

## 1. 최종 판정

v10은 표준 baseline 구현, 독립 calibration 4개 기록, 독립 blind 6개 기록, OpenCV PnP 계열 비교, Open3D 직접 RGB-D odometry 비교, 실행시간 계약과 독립 재집계까지 완료했다.

핵심 판정은 다음과 같다.

| 항목 | 결과 | 판정 |
| --- | ---: | --- |
| 독립 calibration 기록 | 4개 | 충족 |
| 독립 blind 기록 | 6개 | 충족 |
| 전체 테스트 | 199개 통과 | 구현 계약 통과 |
| Synthetic baseline smoke | 80개 시도, 정상 60, 의도된 실패 20 | 통과 |
| Sparse blind 관측행 | 146,268 | 감사 통과 |
| Open3D blind 관측행 | 34,416 | 감사 통과 |
| Balanced 평균 pair gain | 1.14% | 평균은 양수 |
| Balanced 음수 기록 | 4/6 | 일반화 gate 실패 |
| Balanced worst-record gain | -6.18% | 실패 |
| Balanced pair severe harm | 2.10% | zero-harm gate 실패 |
| Balanced translation drift 감소 | 42.49% | Half보다 개선 |
| Balanced rotation drift 감소 | 53.84% | Half보다 개선 |
| 표준 Tier-1 PnP gate | 실패 | 추가 가치 미입증 |
| Open3D cross-family 경쟁력 gate | 실패 | 직접 RGB-D family 우위 미입증 |
| Runtime contract | 통과 | 계측 완전성 확인 |
| Local BA, ORB-SLAM2, ORB-SLAM3 | 미진행 | 사전 No-go 적용 |

가장 정확한 결론은 다음과 같다.

> 기존 6개 개발 기록에서 강했던 dual-mode estimator는 새로운 6개 blind 기록에서 trajectory drift를 줄였지만, pairwise 정확도와 tail reliability가 기록 간에 안정적으로 일반화되지 않았다. 따라서 표준 sparse PnP보다 우수하다는 주장과 downstream SLAM 통합은 사전 계약에 따라 보류한다.

## 2. 데이터와 분할

### 2.1 Calibration 기록

1. `rgbd_dataset_freiburg3_sitting_static`
2. `rgbd_dataset_freiburg3_sitting_xyz`
3. `rgbd_dataset_freiburg3_walking_static`
4. `rgbd_dataset_freiburg3_walking_xyz`

### 2.2 Blind 기록

1. `rgbd_dataset_freiburg3_sitting_rpy`
2. `rgbd_dataset_freiburg3_sitting_halfsphere`
3. `rgbd_dataset_freiburg3_walking_rpy`
4. `rgbd_dataset_freiburg3_walking_halfsphere`
5. `rgbd_dataset_freiburg3_nostructure_texture_far`
6. `rgbd_dataset_freiburg3_structure_texture_far`

### 2.3 제외 기록

`rgbd_dataset_freiburg3_nostructure_notexture_far`는 평균 correspondence가 약 9.23개이고 baseline pose-valid fraction이 약 0.685라서 evaluation-readiness 기준을 통과하지 못했다. 결과를 본 뒤 제외한 것이 아니라, 사전 정의한 correspondence와 pose-validity gate에서 차단했다.

### 2.4 무결성

모든 사용 기록은 다음을 통과했다.

1. Canonical source identity
2. Archive SHA-256
3. RGB-depth association
4. Ground-truth coverage
5. Timestamp monotonicity
6. Intrinsics와 depth scale 확인
7. 최소 physical-pair 수
8. 평균 correspondence 수
9. Baseline pose-validity
10. Runtime logging readiness

Split manifest SHA-256은 다음과 같다.

```text
63ae668b8a4cf50f8e2d3ede15d57e175eb5c47628e3f22339ddbfd48f8dc3cd
```

## 3. Tier-1 표준 PnP calibration

Calibration grid는 다음 82개 configuration으로 구성됐다.

1. Iterative PnP: 20개
2. EPnP: 20개
3. AP3P: 20개
4. P3P: 20개
5. Baseline-mask LM: 2개

선택 순서는 다음과 같이 동결했다.

1. Severe harm 최소
2. Failure 최소
3. Worst-record loss 최소
4. Record-equal mean loss 최소
5. Runtime 최소

Calibration에서 선택된 primary Tier-1 baseline은 다음이다.

```text
method: mask_lm_frozen
candidate: mask_lm_c1
LM iterations: 50
config SHA-256: 0e849d11a1da2455663df1e9b48346cc466baa4fceb00af1ecc1664fa680bd01
```

이는 평균 이득이 가장 큰 solver를 고른 결과가 아니다. Reliability-first lexicographic rule이 severe harm과 failure를 우선해 기존 branch와 mask를 유지하는 LM을 선택한 결과다.

## 4. Sparse blind 결과

### 4.1 주요 방법

| 방법 | Pair gain | Worst record | Pair harm | Severe harm | Failure rate | Translation drift 감소 | Rotation drift 감소 | End-to-end time |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| No correction | 0.00% | 0.00% | 0.00% | 0.00% | 4.20% | 0.00% | 0.00% | 0.177 s |
| Half | 0.37% | -6.18% | 26.24% | 2.10% | 4.34% | 29.07% | 37.03% | 0.180 s |
| Full | 1.62% | -5.21% | 30.72% | 2.59% | 4.23% | 51.70% | 71.35% | 0.176 s |
| Balanced | 1.14% | -6.18% | 28.34% | 2.10% | 4.34% | 42.49% | 53.84% | 0.201 s |
| Gain-oriented | 1.10% | -6.15% | 30.23% | 2.03% | 4.34% | 48.01% | 65.03% | 0.201 s |
| Extra RANSAC | 0.28% | -11.93% | 39.68% | 2.24% | 4.09% | -1.83% | -0.23% | 0.209 s |
| Mask-LM frozen | 약 0.00% | 약 0.00% | 0.77% | 0.00% | 4.20% | 약 0.00% | 약 0.00% | 0.178 s |
| Iterative frozen | 10.05% | -11.07% | 50.95% | 5.18% | 3.22% | -41.05% | -11.31% | 0.160 s |

Pair gain은 기록별 normalized gain을 동일 비중으로 평균한 값이다. Record-equal mean loss와 pair gain은 baseline loss 규모가 기록마다 다르기 때문에 순위가 다를 수 있다. 따라서 평균 gain 하나만으로 우위를 판단하지 않았다.

### 4.2 Balanced 기록별 안정성

Balanced는 6개 blind 기록 중 2개에서만 비음수 gain을 기록했고 4개에서는 음수였다.

| 진단 | 값 |
| --- | ---: |
| 평균 pair gain | 1.14% |
| 중앙값 pair gain | -0.81% |
| Worst-record pair gain | -6.18% |
| Best-record pair gain | 19.72% |
| 음수 기록 | 4/6 |
| Best record 제외 평균 | -2.58% |
| Primary exact permutation p | 0.96875 |

평균 양수 결과는 `structure_texture_far`의 19.72% 개선에 크게 의존한다. 이 기록을 제외하면 평균은 음수다. 따라서 독립 기록에서 안정적인 일반화를 입증하지 못했다.

### 4.3 Half 대비

Balanced는 Half보다 다음을 개선했다.

1. Pair gain: +0.77%p
2. Translation drift: +13.43%p
3. Rotation drift: +16.81%p

하지만 다음 문제도 있었다.

1. Pair gain bootstrap interval이 0을 포함
2. Worst-record는 사실상 동일
3. Pair harm은 약 2.10%p 증가
4. Severe harm은 0이 아님
5. Runtime은 약 11% 증가

Record-level translation과 rotation RMSE에서는 Balanced가 Half보다 6/6 기록에서 개선됐다. Exact sign test와 permutation test는 각각 0.03125였지만, 다중 비교 Holm 보정 후에는 확정적 우위로 해석하지 않았다.

### 4.4 Full 대비

Balanced는 Full보다 pair harm과 severe harm을 줄였지만, pair gain과 trajectory drift는 Full보다 낮았다.

1. Pair gain 차이: -0.48%p
2. Translation drift 감소 차이: -9.21%p
3. Rotation drift 감소 차이: -17.51%p
4. Pair harm: 약 2.38%p 낮음
5. Severe harm: 약 0.49%p 낮음

즉, blind 기록에서도 Half와 Full의 risk-performance trade-off 자체는 존재했다. 그러나 고정된 temporal disagreement threshold가 기록별 최적 선택을 충분히 일반화하지 못했다.

## 5. 표준 PnP baseline 해석

### 5.1 Calibration-selected primary

Primary standard comparator인 `mask_lm_frozen`은 사실상 No correction과 동일한 결과를 냈다. 이는 약한 baseline을 사후 선택한 것이 아니라 calibration의 reliability-first selection rule이 conservative method를 선택했기 때문이다.

Balanced는 mask-LM보다 평균 normalized gain이 1.14%p 높았지만, 사전 기준인 2%p에 미달했다. 또한 다음 조건을 통과하지 못했다.

1. 모든 기록 비악화
2. Worst-record 비열등
3. Harm 증가 제한
4. Severe harm 0
5. Failure 증가 0

Primary exact permutation p-value는 0.96875였다. 따라서 표준 Tier-1 sparse PnP보다 추가 가치가 입증됐다고 주장할 수 없다.

### 5.2 Iterative PnP의 역설적 결과

Calibration-frozen Iterative PnP는 평균 pair gain 10.05%로 높았지만 다음 문제가 컸다.

1. Worst-record -11.07%
2. Pair harm 50.95%
3. Severe harm 5.18%
4. Translation trajectory -41.05%
5. Rotation trajectory -11.31%

이는 pairwise 평균을 개선하는 solver가 누적 trajectory를 개선한다는 보장이 없다는 기존 관찰을 독립 기록에서도 재확인한다.

### 5.3 EPnP, AP3P, P3P

일부 기록에서는 개선했지만 record shift에 매우 민감했고, default 또는 frozen configuration 모두 큰 음수 worst-record를 만들었다. 따라서 단순히 평균이 좋은 solver를 골라 primary로 바꾸지 않았다.

## 6. Open3D cross-family 결과

Open3D는 sparse correspondence가 아니라 sealed raw RGB-D를 사용한다. 따라서 same-correspondence ablation이 아니며 별도 family 비교다.

### 6.1 Hybrid frozen

| 지표 | Balanced sparse | Open3D hybrid |
| --- | ---: | ---: |
| Pairwise mean loss | 0.04815 | 0.00617 |
| Worst-record mean loss | 0.10868 | 0.02171 |
| Segment translation RMSE | 0.328 m | 0.809 m |
| Segment rotation RMSE | 10.40° | 19.71° |
| Pair harm | 28.34% | 40.16% |
| Severe harm | 2.10% | 18.53% |
| Failure rate | 4.34% | 0.00% |
| End-to-end time | 0.201 s | 1.385 s |

Open3D hybrid는 pairwise bounded loss와 failure rate에서 강했지만, segment-relative trajectory RMSE, pair harm, severe harm과 runtime에서는 Balanced보다 불리했다.

Cross-family gate는 다음 이유로 실패했다.

1. 모든 error metric을 지배하지 못함
2. Pairwise mean loss accuracy를 95% 이상 유지하지 못함
3. Failure rate가 Open3D보다 높음
4. Worst-record pairwise loss가 Open3D보다 큼

Balanced는 runtime과 pair harm에서는 우위였고 segment trajectory RMSE도 낮았지만, 사전 Pareto 조건 전체를 충족하지 못했다.

### 6.2 Color term

Open3D color-term은 일부 기록에서 크게 발산해 평균적으로 부적절했다. Hybrid term을 대표 direct RGB-D comparator로 유지한다.

## 7. Gate 결과

| Gate | 결과 |
| --- | --- |
| Pairwise accuracy | 실패 |
| Trajectory accuracy | 실패 |
| Runtime contract | 통과 |
| Standard Tier-1 PnP | 실패 |
| Open3D cross-family | 실패 |
| Local BA accuracy Go | false |
| ORB-SLAM2 odometry Go | false |
| ORB-SLAM2 full-system Go | false |
| ORB-SLAM3 Go | false |
| Pre-gate efficiency Go | false |
| Natural-bias pilot Go | false |

Local BA와 ORB-SLAM 계열을 진행하지 않은 것은 작업 누락이 아니다. 사전 등록된 Accuracy Gate와 trajectory gate가 실패했기 때문에 downstream 통합을 중단한 것이다.

## 8. 환경 문제와 최종 해결

초기 calibration은 다음 환경에서 실행됐다.

```text
Python 3.11.9
OpenCV 4.10.0
NumPy 2.2.6
SciPy 1.16.3
pandas 2.3.2
scikit-learn 1.9.1
Open3D 0.19.0
```

후속 감사가 Python 3.12와 OpenCV 4.13 환경에서 실행되며 configuration hash mismatch가 발생했다. 이는 결과 손상이 아니라 서로 다른 library version을 섞지 않기 위한 fail-closed 동작이었다.

최종 해결 내용:

1. `.venv-v10` 전용 환경 생성
2. `requirements-v10-lock.txt` exact version 고정
3. 모든 v10 entry point에 환경 guard 추가
4. BLAS thread 1개 고정
5. Registry library version 검사
6. Environment validation receipt 생성
7. Bootstrap 및 validation PowerShell script 추가
8. Large-CSV dtype warning 제거
9. GitHub Actions에 Python 3.11.9 v10 contract job 추가

최종 exact-lock environment에서 전체 테스트와 감사가 통과했다.

## 9. 재현성 결과

| 검증 | 결과 |
| --- | ---: |
| 전체 테스트 | 199 passed |
| Synthetic attempts | 80 |
| Synthetic valid poses | 60 |
| Retained intended failures | 20 |
| Sparse blind raw rows | 146,268 |
| Sparse physical method-pairs | 24,293 |
| Sparse retained failures | 5,196 |
| Open3D blind raw rows | 34,416 |
| Open3D physical method-pairs | 5,716 |
| Open3D retained failures | 0 |
| V10 independent audit | pass |
| Environment receipt | pass |

기존 v7, v8, v9 frozen 결과와 `v0.9.0-alpha.2` release는 변경하지 않았다.

## 10. 현재 주장 가능한 내용

1. 표준 OpenCV PnP와 Open3D RGB-D baseline을 동일한 독립 split에서 실행했다.
2. Balanced는 blind 기록에서 평균 pair gain이 소폭 양수였고 trajectory drift를 Half보다 줄였다.
3. Balanced는 4/6 기록에서 pair gain이 음수였고 frozen reliability gate를 통과하지 못했다.
4. Calibration-selected Tier-1 standard PnP보다 우위가 입증되지 않았다.
5. Open3D hybrid와의 cross-family 경쟁력 gate를 통과하지 못했다.
6. Environment mismatch를 fail-closed 방식으로 탐지하고 exact-lock validation으로 해결했다.
7. Negative result와 No-go를 포함한 전체 실험이 재현 가능하게 보존됐다.

## 11. 아직 주장할 수 없는 내용

1. SLAM-ABC가 표준 sparse PnP보다 일반적으로 우수함
2. SLAM-ABC가 direct RGB-D odometry보다 우수함
3. Local BA나 ORB-SLAM2/3 성능 개선
4. Natural feature-localization bias 보정
5. 실시간 배포 준비
6. 선택적 correction의 safety guarantee

## 12. 다음 연구 방향

v10 blind 결과를 다시 튜닝에 사용하지 않는다. 이 기록은 최종 blind evidence로 보존한다.

다음 버전은 별도의 development data를 사용해 다음 원인을 분석해야 한다.

1. Texture-rich structured scene에서 큰 이득이 발생한 이유
2. RPY와 halfsphere 기록에서 음수 gain이 발생한 이유
3. Half-Full disagreement threshold의 motion-regime dependence
4. Pairwise gain과 segment trajectory objective의 충돌
5. Severe harm을 유발하는 branch transition 패턴
6. Direct RGB-D hybrid의 pairwise 우위와 trajectory 열위 원인
7. Natural bias 또는 corruption severity를 online에서 식별할 수 있는지

우선순위는 다음과 같다.

1. Blind failure taxonomy와 slice analysis
2. 별도 development records 확보
3. Motion-regime-conditioned profile 설계
4. Pairwise와 trajectory의 multi-objective calibration
5. Natural anchor pilot
6. 새 방법을 또 다른 독립 test set에서 평가

ORB-SLAM2 통합은 새 방법이 새로운 독립 pairwise 및 trajectory gate를 통과한 뒤에만 재개한다.

## 13. 최종 결론

v10은 기대한 양의 일반화 결과보다 더 중요한 사실을 확인했다.

> 개발 기록에서 강했던 dual-mode correction은 새로운 blind 기록에서 trajectory drift는 줄였지만 pairwise reliability가 일관되게 일반화되지 않았다. 표준 PnP와 direct RGB-D baseline을 추가한 결과, 현재 알고리즘은 paper-quality superiority gate를 통과하지 못했다.

이는 프로젝트 실패가 아니다. 약한 내부 baseline만 사용한 성능 주장을 막고, 실제 독립 기록과 표준 baseline에서 방법의 한계를 정량적으로 확인한 결과다. 다음 개선은 v10 blind set을 재튜닝하는 방식이 아니라, 별도 development data에서 failure mechanism을 해결한 뒤 새로운 test set으로 다시 검증해야 한다.
