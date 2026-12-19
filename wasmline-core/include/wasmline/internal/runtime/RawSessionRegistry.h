/**
 * Defines the internal native Core Wasm raw session registry.
 *
 * Date: 2026-08-25
 * Author: crowforkotlin
 */

#pragma once

#include <cstdint>
#include <memory>
#include <mutex>
#include <shared_mutex>
#include <string>
#include <string_view>
#include <unordered_map>
#include <vector>

#include "wasmline/invocation/RawWasmTypes.h"
#include "wasmline/runtime/RawModuleSession.h"

namespace wasmline {

    /**
     * Owns implicit and explicitly instantiated Core Wasm raw sessions.
     *
     * Date: 2026-08-25
     * Author: crowforkotlin
     */
    class RawSessionRegistry final {
    public:
        /** Creates a registry coordinated by the runtime lifecycle mutex. */
        explicit RawSessionRegistry(std::shared_mutex& lifecycleMutex) noexcept;

        /** Invokes an export on the artifact's implicit raw session. */
        InvocationResult invoke(const std::string& artifactKey, std::string_view exportName, const std::vector<RawValue>& arguments);

        /** Instantiates one explicit raw session. */
        InvocationResult instantiate(const std::string& artifactKey, const std::string& sessionKey,
                                     const std::vector<RawImportDefinition>& imports, RawImportCallback callback,
                                     RawImportBufferFree bufferFree, void* callbackUser, RawImportUserFinalizer userFinalizer,
                                     std::string memoryExportName);

        /** Invokes an export on an explicit raw session. */
        InvocationResult invokeInstance(const std::string& sessionKey, std::string_view exportName, const std::vector<RawValue>& arguments);

        /** Reads bytes from an explicit raw session into caller-owned storage. */
        InvocationResult readMemory(const std::string& sessionKey, uint64_t offset, uint8_t* destination, uint64_t length);

        /** Writes bytes to an explicit raw session. */
        InvocationResult writeMemory(const std::string& sessionKey, uint64_t offset, const uint8_t* bytes, uint64_t length);

        /** Returns an explicit raw session memory size. */
        InvocationResult memorySize(const std::string& sessionKey, bool pages);

        /** Grows an explicit raw session memory. */
        InvocationResult growMemory(const std::string& sessionKey, uint64_t deltaPages);

        /** Releases one explicit raw session. */
        void release(const std::string& sessionKey);

        /** Prepares a raw export handle on an artifact's implicit raw session. */
        uint64_t prepareExport(const std::string& artifactKey, std::string_view exportName);

        /** Prepares a raw export handle on an explicit raw session. */
        uint64_t prepareInstanceExport(const std::string& sessionKey, std::string_view exportName);

        /** Closes a prepared raw export handle. */
        void closePreparedExport(uint64_t handle);

        /** Invokes a prepared scalar export directly without heap allocations on the success path. */
        bool invokePreparedScalar(uint64_t handle, const RawValue::Type* expectedParams, size_t paramCount,
                                  const RawValue::Type* expectedResults, size_t resultCount, wasmtime_val_raw_t* slots, size_t slotCount,
                                  WasmlineErrorCode* outErrorCode) const;

        /** Detaches every raw session associated with an artifact. */
        std::vector<std::shared_ptr<RawModuleSession>> detachArtifact(const std::string& artifactKey);

        /** Detaches all raw sessions. */
        std::vector<std::shared_ptr<RawModuleSession>> detachAll();

    private:
        /**
         * Associates an explicit raw session with its source artifact.
         *
         * Date: 2026-08-25
         * Author: crowforkotlin
         */
        struct ExplicitEntry {
            /** Source artifact key. */
            std::string artifactKey;
            /** Retained session. */
            std::shared_ptr<RawModuleSession> session;
        };

        struct PreparedExportSlot {
            uint32_t generation = 1;
            bool active = false;
            std::string ownerKey;
            std::shared_ptr<RawModuleSession> session;
            const RawModuleSession::PreparedExport* prepared = nullptr;
        };

        uint64_t allocatePreparedSlot(std::string ownerKey, std::shared_ptr<RawModuleSession> session,
                                      const RawModuleSession::PreparedExport* prepared);
        void invalidatePreparedForOwner(const std::string& ownerKey);
        void invalidatePreparedForSessions(const std::vector<std::shared_ptr<RawModuleSession>>& sessions);
        void invalidateAllPrepared();

        std::shared_ptr<RawModuleSession> findImplicit(const std::string& artifactKey) const;
        std::shared_ptr<RawModuleSession> findExplicit(const std::string& sessionKey) const;
        std::shared_ptr<RawModuleSession> getOrCreate(const std::string& artifactKey);

        std::shared_mutex& lifecycleMutex_;
        std::mutex creationMutex_;
        mutable std::shared_mutex mutex_;
        mutable std::shared_mutex preparedMutex_;
        std::vector<PreparedExportSlot> preparedSlots_;
        std::vector<uint32_t> freePreparedSlots_;
        std::unordered_map<std::string, std::shared_ptr<RawModuleSession>> implicitSessions_;
        std::unordered_map<std::string, ExplicitEntry> explicitSessions_;
        std::unordered_map<std::string, ExplicitEntry> pendingSessions_;
    };
} // namespace wasmline
