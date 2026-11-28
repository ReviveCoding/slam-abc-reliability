# SLAM A·B·C v9 재현 안내

## 1. 패키지 범위

이 패키지는 다음을 재현한다.

1. v8 frozen profile의 수치적 회귀 검증
2. 독립 TUM RGB-D 기록의 네트워크·offline archive acquisition
3. Structural data quality와 source-level split sealing
4. Regret-weighted nested record-LORO Pre-gate v2
5. Blind runner의 No-go 처리
6. Accuracy integration과 real-time deployment readiness 분리
7. Frozen five-seed correction models
8. 테스트와 독립 감사

새 blind RGB-D archive는 포함되지 않는다. 실행 환경의 DNS 실패는 `results/v9_data/acquisition.json`에 보존되어 있다.

## 2. 환경

Python 3.12 계열과 다음 패키지가 필요하다.

```text
numpy
pandas
scipy
scikit-learn
opencv-python-headless
pytest
```

권장 환경 변수:

```bash
export OPENBLAS_NUM_THREADS=1
export OMP_NUM_THREADS=1
export MKL_NUM_THREADS=1
```

## 3. 기본 재현

```bash
python -m pytest -q
python scripts/audit_v7.py
python scripts/audit_v8.py
python scripts/audit_v9.py
```

기대 결과:

```text
101 passed
v7 audit: 40 passed, 0 failed
v8 audit: 43 passed, 0 failed
v9 audit: 47 passed, 0 failed
```

## 4. v9 실행

```bash
python experiments/freeze_v9_protocol.py
python experiments/run_v9_development_regression.py
python experiments/run_v9_pregate_regret.py
python experiments/run_v9_blind_pairwise.py
python experiments/run_v9_native_readiness.py
```

`run_v9_pregate_regret.py`가 가장 오래 걸린다.

## 5. 독립 데이터 확보

### 네트워크 다운로드

```bash
python scripts/acquire_v9_data.py \
  --download \
  --output-root data_v9 \
  --receipt results/v9_data/acquisition.json \
  --minimum 10
```

### Offline archive import

네트워크 가능한 다른 환경에서 TUM `.tgz` 파일을 다운로드한 뒤 한 디렉터리에 넣는다.

```bash
python scripts/acquire_v9_data.py \
  --offline-archive-dir /path/to/tum_archives \
  --output-root data_v9 \
  --receipt results/v9_data/acquisition.json \
  --minimum 10
```

적격 기록 10개 이상이면 `data_v9/split_manifest.json`이 생성된다.

기존 개발 기록을 calibration 또는 blind로 재명명하면 안 된다.

## 6. Feature cache 준비

각 sealed recording에 대해:

```bash
python scripts/prepare_v9_sequence.py \
  data_v9/recordings/<record>/<rgbd_dataset_directory> \
  --max-frames 240 \
  --stride 3 \
  --build-cache
```

## 7. Blind 실행

```bash
python experiments/run_v9_blind_pairwise.py \
  --manifest data_v9/split_manifest.json \
  --output results/v9_blind
```

Blind 기록이 6개 미만이면 기존 개발 기록으로 대체하지 않고 No-go receipt를 생성한다.

## 8. Native readiness

```bash
python experiments/run_v9_native_readiness.py
```

- Local BA 정확도 실험은 독립 blind 기록 6개 이상과 Balanced Accuracy Gate 통과가 필요하다.
- 실시간 배포 승격은 local BA accuracy 성공과 Pre-gate Efficiency Gate 통과가 모두 필요하다.

## 9. 주요 결과 위치

| 내용 | 위치 |
|---|---|
| Frozen protocol | `protocol_v9.json`, `results/v9_protocol/` |
| 데이터 acquisition | `results/v9_data/` |
| v8 regression | `results/v9_protocol/development_regression/` |
| Frozen models | `results/v9_models/` |
| Pre-gate v2 | `results/v9_pregate/` |
| Blind completion | `results/v9_blind/` |
| Native readiness | `results/v9_native/` |
| 감사 | `results/v9_audits/` |
| 주장 범위 | `CLAIM_LEDGER.md` |
| 실패 원장 | `FAILURE_LEDGER.jsonl` |

## 10. 현재 결과 경계

현재 패키지는 환경 일반화, local BA 개선, ORB-SLAM3 우위, natural feature-bias correction을 입증하지 않는다. 새 독립 기록이 확보되기 전까지 profile threshold와 teacher objective를 더 수정하지 않는 것이 v9 계약이다.
