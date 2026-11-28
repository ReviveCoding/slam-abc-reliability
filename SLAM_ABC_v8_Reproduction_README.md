# SLAM A·B·C v8 재현 안내

## 1. 패키지 범위

이 패키지는 v8 정책 동결, 기존 6개 개발 기록의 stochastic stress audit, nested record-LORO Pre-gate 평가, teacher 재생 감사, B 특징 계약, native Go/No-go 계약을 재현한다.

포함된 v7 cache와 결과를 사용하므로 원본 RGB/depth archive 없이도 v8 분석을 재생할 수 있다.

새 blind 데이터는 포함되지 않는다. `results/v8_data/external_data_attempt.json`에 확보 실패가 기록돼 있다.

## 2. 환경

Python 3.12 계열과 다음 핵심 패키지가 필요하다.

```text
numpy
pandas
scipy
scikit-learn
opencv-python-headless
pytest
```

## 3. 기본 검사

```bash
export OPENBLAS_NUM_THREADS=1
export OMP_NUM_THREADS=1
python -m pytest -q
python scripts/audit_v7.py
python scripts/audit_v8.py
```

기대 결과:

```text
95 passed
v7 audit: 40 passed, 0 failed
v8 audit: 43 passed, 0 failed
```

## 4. v8 실행

```bash
python experiments/run_v8_profile_audit.py
python experiments/run_v8_pregate_nested.py
python experiments/audit_v8_teacher.py
python experiments/run_b_v8_contract.py
python experiments/run_v8_native_readiness.py
```

Pre-gate nested 평가가 가장 오래 걸린다.

## 5. 데이터 확보 시도

공식 TUM 경로 probe:

```bash
python scripts/acquire_v8_data.py \
  --output results/v8_data/external_data_attempt.json \
  --data-root data_v8 \
  --timeout 3
```

실제 다운로드가 가능한 환경에서는 `--download`를 추가한다.

기존 개발 기록을 blind test로 재명명하면 안 된다.

## 6. 주요 결과 위치

| 결과 | 경로 |
| --- | --- |
| Frozen protocol | `protocol_v8.json` |
| Policy hash | `results/v8_protocol/` |
| 데이터 시도 | `results/v8_data/` |
| Profile stress | `results/v8_profiles/` |
| Nested Pre-gate | `results/v8_pregate/` |
| Teacher audit | `results/v8_teacher_audit/` |
| B contract | `results/v8_b/` |
| Native readiness | `results/v8_native/` |
| Tests and audit | `results/v8_audits/` |

## 7. Native 단계

`results/v8_native/readiness.json`의 `local_ba_go`가 true일 때만 native local BA 실험으로 진행한다.

v8 결과에서는 다음 사유로 false다.

1. 독립 blind 기록 없음
2. Balanced blind Go 미평가
3. Pre-gate 계산 감소 45.66%, 목표 50% 미달
