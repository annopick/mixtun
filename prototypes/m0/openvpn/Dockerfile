FROM python:3.12-slim@sha256:78387bc3881b8273120a12ebe6c1ab22b018ccc2c9adf565ae1ac9b536e184ea
RUN apt-get update && apt-get install -y --no-install-recommends \
    g++=4:14.2.0-1 libasio-dev=1:1.30.2-1 libssl-dev=3.5.10-1~deb13u1 \
    liblz4-dev=1.10.0-4 openvpn=2.6.14-1+deb13u4 openssl=3.5.10-1~deb13u1 \
    libfmt-dev=10.1.1+ds1-4
WORKDIR /core
ADD --checksum=sha256:81317ad6593bbe2d60ecd795822396fc8b3969a8808c51ad571f1ad64c2046b3 https://codeload.github.com/OpenVPN/openvpn3/tar.gz/refs/tags/release/3.10.1 /src.tar.gz
RUN tar xzf /src.tar.gz --strip-components=1
ENV FLAGS="-std=c++20 -I. -Iclient -DUSE_ASIO -DASIO_STANDALONE -DUSE_OPENSSL -DHAVE_LZ4 -DUSE_TUN_BUILDER"
RUN g++ $FLAGS -c client/ovpncli.cpp -o core.o
COPY probe.cpp .
RUN g++ $FLAGS probe.cpp core.o -lssl -lcrypto -llz4 -lfmt -pthread -o /probe
WORKDIR /lab
COPY lab.sh verify.sh /
ENTRYPOINT ["sh", "/lab.sh"]
