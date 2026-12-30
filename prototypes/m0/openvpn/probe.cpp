#include <sys/socket.h>
#include <unistd.h>
#include <iostream>
#include <fstream>
#include <client/ovpncli.hpp>
#define OPENVPN_LOG_NTNL(x) ((void)0)
#include <openvpn/client/dns.hpp>

using namespace openvpn::ClientAPI;
using std::string;

class Probe final : public OpenVPNClient {
    int peer = -1;

public:
    bool connected = false;
    ~Probe() override { if (peer >= 0) close(peer); }

    bool tun_builder_new() override { return true; }
    bool tun_builder_set_remote_address(const string &, bool) override { return true; }
    bool tun_builder_set_session_name(const string &) override { return true; }
    bool tun_builder_set_mtu(int) override { return true; }
    bool tun_builder_add_address(const string &, int, const string &, bool, bool) override {
        return true;
    }
    bool tun_builder_add_route(const string &address, int prefix, int, bool) override {
        std::cout << "route " << address << "/" << prefix << std::endl;
        return true;
    }
    bool tun_builder_add_dns_server(const string &address, bool) override {
        std::cout << "dns " << address << std::endl;
        return true;
    }
    bool tun_builder_add_dns_options(const openvpn::DnsOptions &options) override {
        for (const auto &[priority, server] : options.servers)
            for (const auto &entry : server.addresses)
                std::cout << "dns " << entry.address.to_string() << std::endl;
        return true;
    }
    bool tun_builder_reroute_gw(bool v4, bool v6, unsigned) override {
        if (v4 || v6) std::cout << "redirect ignored " << v4 << " " << v6 << std::endl;
        return true;
    }
    int tun_builder_establish() override {
        // Core 接管一端，保留另一端，不创建系统 TUN。
        int pair[2];
        if (socketpair(AF_UNIX, SOCK_DGRAM, 0, pair)) return -1;
        if (peer >= 0) close(peer);
        peer = pair[1];
        return pair[0];
    }
    void event(const Event &e) override {
        std::cout << "event " << e.name << std::endl;
        if (e.fatal) std::cerr << e.info << std::endl;
        if (e.name == "CONNECTED") connected = true;
        if (connected || e.fatal) stop();
    }
    bool pause_on_connection_timeout() override { return false; }
    void log(const LogInfo &) override {}
    void acc_event(const AppCustomControlMessageEvent &) override {}
    void external_pki_cert_request(ExternalPKICertRequest &r) override { r.error = true; }
    void external_pki_sign_request(ExternalPKISignRequest &r) override { r.error = true; }
};

int main() {
    Probe client;
    Config config;
    config.connTimeout = 8;
    config.content = OpenVPNClientHelper().merge_config("client.ovpn", true).profileContent;
    if (client.eval_config(config).error) return 2;
    if (std::ifstream input{"supplied"}; input) {
        ProvideCreds credentials;
        credentials.username = "lab";
        std::getline(input, credentials.password);
        if (client.provide_creds(credentials).error) return 3;
    }
    const auto result = client.connect();
    return result.error || !client.connected;
}
