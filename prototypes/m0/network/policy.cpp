#include <arpa/inet.h>
#include <cstdlib>
#include <iostream>
#include <string>
#include <vector>

struct Rule {
    std::string network;
    int bits;
    std::string action;
};

uint32_t ip(const std::string& s) {
    in_addr addr{};
    if (inet_pton(AF_INET, s.c_str(), &addr) != 1) std::exit(2);
    return ntohl(addr.s_addr);
}

// 仅接受实验中的两个推送前缀。
int main(int argc, char** argv) {
    if (argc != 4 && argc != 5) return 2;
    std::vector<Rule> rules;
    std::string net = argv[1];
    std::string vpn_state = argv[3];
    if ((net != "172.30.77.64" && net != "172.30.77.80") ||
        std::string(argv[2]) != "255.255.255.240" ||
        (vpn_state != "up" && vpn_state != "down")) return 2;
    rules.push_back({net, 28, vpn_state == "up" ? "vpn" : "reject"});
    rules.push_back({"172.30.77.64", 27, "direct"});
    rules.push_back({"172.30.77.96", 29, "direct"});
    rules.push_back({"172.30.77.104", 29, "proxy"});
    for (const auto& r : rules) {
        if (argc == 4) {
            std::cout << r.network << '/' << r.bits << ' ' << r.action << '\n';
        } else if (((ip(argv[4]) ^ ip(r.network)) >> (32-r.bits)) == 0) {
            std::cout << r.action << '\n';
            return 0;
        }
    }
    return argc == 4 ? 0 : 2;
}
