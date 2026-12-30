#include "probe.h"
#include <napi/native_api.h>

namespace {
napi_value AbiVersion(napi_env env, napi_callback_info)
{
    napi_value result;
    if (napi_create_uint32(env, mixtun_m0_abi_version(), &result) != napi_ok) {
        napi_throw_error(env, nullptr, "Cannot read ABI version");
        return nullptr;
    }
    return result;
}

napi_value Init(napi_env env, napi_value exports)
{
    napi_value fn;
    if (napi_create_function(env, "abiVersion", NAPI_AUTO_LENGTH, AbiVersion, nullptr, &fn) != napi_ok ||
        napi_set_named_property(env, exports, "abiVersion", fn) != napi_ok) {
        napi_throw_error(env, nullptr, "Cannot export abiVersion");
        return nullptr;
    }
    return exports;
}

napi_module module = {
    .nm_version = NAPI_MODULE_VERSION,
    .nm_register_func = Init,
    .nm_modname = "mixtun_probe",
};

__attribute__((constructor)) void Register()
{
    napi_module_register(&module);
}
}
