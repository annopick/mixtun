ARG SING_BOX_IMAGE=ghcr.io/sagernet/sing-box@sha256:6b1addb0c697cf7b8eb6ae6ff10466bf75744dd09f486ec60eb48a5386ae9bbb
FROM ${SING_BOX_IMAGE} AS sing
FROM ghcr.io/xtls/xray-core@sha256:3041edb72f2b2cab0628f2bc22e83b0300a60aba3c1ee0a7264bd98997e01194 AS xray
FROM alpine@sha256:4b7ce07002c69e8f3d704a9c5d6fd3053be500b7f1c69fc0d80990c2ad8dd412
RUN apk add --no-cache python3=3.12.16-r0 iproute2=6.15.0-r0 openvpn=2.6.23-r1 openssl=3.5.10-r0 g++=14.2.0-r6
COPY --from=sing /usr/local/bin/sing-box /usr/local/bin/
COPY --from=xray /usr/local/bin/xray /usr/local/bin/
WORKDIR /lab
COPY policy.cpp test_policy.py ./
RUN g++ -std=c++20 -Wall -Werror policy.cpp -o policy && python3 -B -m unittest
COPY *.py ./
COPY push.sh ./
