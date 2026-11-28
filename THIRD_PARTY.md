# 데이터와 외부 의존성 출처

## TUM RGB-D

실제 영상 실험에는 TUM RGB-D의 `rgbd_dataset_freiburg1_xyz`, `rgbd_dataset_freiburg1_rpy`, `rgbd_dataset_freiburg1_desk` 일부를 사용했다.

출처: Jürgen Sturm, Nikolas Engelhard, Felix Endres, Wolfram Burgard, Daniel Cremers, A Benchmark for the Evaluation of RGB-D SLAM Systems, IROS 2012.

- [공식 데이터셋과 라이선스 안내](https://cvg.cit.tum.de/data/datasets/rgbd-dataset)
- [공식 다운로드](https://cvg.cit.tum.de/data/datasets/rgbd-dataset/download)
- [공식 파일 형식과 보정값](https://cvg.cit.tum.de/data/datasets/rgbd-dataset/file_formats)
- [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

공식 안내는 별도 표시가 없는 TUM RGB-D 자료를 CC BY 4.0으로 제공한다. 이 패키지는 원본 RGB·depth PNG와 원본 TGZ를 포함하지 않는다. 파생 기하 배열, 모델 입력과 결과에는 위 데이터셋의 출처가 적용된다.

변경 내용: 시간별 일부 프레임 선택, RGB·depth 연결, ORB 특징과 3D 대응점 추출, 참조 자세 보간, 학습·보정·시험 분리, 명시적 합성 pixel 오염 주입, PnP와 키프레임 정책 실행, 지표 집계. 원자료 저자가 이 구현이나 결론을 승인했다는 의미는 없다.

`provenance`에 기록한 SHA-256은 이 실행에서 받은 파일의 내용 식별값이다. 공식적으로 공표된 체크섬과 독립 검증한 인증값으로 표현하지 않는다.

## Python 의존성

NumPy, SciPy, OpenCV를 설치된 공개 패키지로 사용했다. 이 ZIP에는 해당 라이브러리 바이너리나 소스 배포물을 포함하지 않는다. 정확한 실행 버전은 `requirements.txt`와 환경 기록에 있다.

OpenCV PnP의 자세 방향과 refinement 계약은 [OpenCV 4.13 공식 문서](https://docs.opencv.org/4.13.0/d5/d1f/calib3d_solvePnP.html)를 따른다. 이 프로젝트의 PnP 출력은 기준 카메라 좌표계에서 현재 카메라 자세가 되도록 역변환한다.

## 관련 연구와 구현 구분

`notes`와 `REPORT_KO.md`의 선행연구 링크는 수학적 구성 및 기존 SLAM 연구와의 경계를 설명한다. 이 패키지의 실험 수치를 해당 논문의 결과로 인용하지 않는다. ORB-SLAM3 소스는 이 패키지에 포함하지 않았고 native backend에 대한 변경도 수행하지 않았다.
