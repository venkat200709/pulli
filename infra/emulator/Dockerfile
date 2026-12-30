FROM amazonlinux:2023@sha256:e07470f44106801bb05869f234fb902712e1aaf5dc6c55d57bfe0c098caab92c AS fetch
ARG VERSION=1.0.1425
ARG SHA256=9f31d687f602e0fab7fbbffe9341ed66ccb6f7c00a7950e2c016a21087e1f139
RUN --mount=type=secret,id=ca,target=/run/ca.crt \
    if [ -s /run/ca.crt ]; then export CURL_CA_BUNDLE=/run/ca.crt; fi; \
    n=0; until curl -fsSL --continue-at - --connect-timeout 60 --speed-limit 1000 --speed-time 60 -o /aws-emulator.rpm \
    "https://downloads.aws.com/aws-emulator/packages/aws-emulator/LTS/aws-emulator-${VERSION}-1-x86_64.rpm"; \
    do n=$((n + 1)); [ $n -lt 20 ] || exit 1; sleep 5; done; \
    echo "${SHA256}  /aws-emulator.rpm" | sha256sum -c -

FROM amazonlinux:2023@sha256:e07470f44106801bb05869f234fb902712e1aaf5dc6c55d57bfe0c098caab92c
RUN --mount=type=bind,from=fetch,source=/aws-emulator.rpm,target=/tmp/aws-emulator.rpm \
    rpm -i /tmp/aws-emulator.rpm
RUN mkdir -p /home/emulator/.aws/emulator && chown -R 10001:10001 /home/emulator
USER 10001:10001
ENV HOME=/home/emulator EMULATOR_TELEMETRY=off
ENTRYPOINT ["aws-emulator"]
