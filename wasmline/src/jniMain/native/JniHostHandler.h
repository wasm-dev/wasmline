/**
 * Defines the JNI outbound handler.
 *
 * Date: 2026-08-02
 * Author: crowforkotlin
 */

#pragma once
#include <map>
#include <mutex>
#include <string>
#include <string_view>
#include "jni.h"
#include "wasmline/runtime/OutboundHandler.h"

/** Forwards outbound calls from Wasm to a Java dispatcher. */
class JniHostHandler : public wasmline::OutboundHandler {
public:
    /** Creates a handler for the Java dispatcher. */
    JniHostHandler(JNIEnv* env, jobject dispatcher);

    /** Releases JNI references owned by the handler. */
    ~JniHostHandler() override;

    /** Dispatches an outbound call to Java. */
    std::string onOutboundInvoke(std::string_view action, std::string_view payload) override;

    /** Reports whether the Java dispatcher and its method were resolved. */
    bool isValid() const noexcept;

private:
    jstring getOrCacheAction(JNIEnv* env, std::string_view action, bool* isLocalOut);

    JavaVM* jvm = nullptr;
    jobject javaDispatcherRef = nullptr;
    jmethodID dispatchMethodId = nullptr;
    std::mutex actionCacheMutex_;
    std::map<std::string, jstring, std::less<>> actionCache_;
};
