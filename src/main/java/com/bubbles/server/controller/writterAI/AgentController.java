package com.bubbles.server.controller.writterAI;

import com.bubbles.common.context.BaseContext;
import com.bubbles.common.result.Result;
import com.bubbles.pojo.dto.AgentChatRequestDTO;
import com.bubbles.pojo.entity.UserApiKey;
import com.bubbles.server.service.AgentService;
import com.bubbles.server.service.UserApiKeyService;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;

import java.io.IOException;
import java.util.List;
import java.util.Map;

@Slf4j
@RestController
@RequestMapping("/user/agent")
@RequiredArgsConstructor
@Tag(name = "AI Agent", description = "AI写作助手对话接口")
public class AgentController {

    private final AgentService agentService;
    private final UserApiKeyService userApiKeyService;

    private void injectUserApiKey(AgentChatRequestDTO request) {
        Long userId = BaseContext.getCurrentId();
        if (userId == null) return;
        try {
            List<UserApiKey> keys = userApiKeyService.getActiveKeys(userId);
            for (UserApiKey k : keys) {
                if (k.getApiKey() != null && !k.getApiKey().isEmpty()
                        && request.getApiKey() == null) {
                    request.setApiKey(k.getApiKey());
                }
                if (k.getBaseUrl() != null && !k.getBaseUrl().isEmpty()
                        && request.getBaseUrl() == null) {
                    request.setBaseUrl(k.getBaseUrl());
                }
                if (k.getModel() != null && !k.getModel().isEmpty()
                        && request.getModel() == null) {
                    request.setModel(k.getModel());
                }
            }
        } catch (Exception e) {
            log.warn("[Agent] Failed to inject user API key: {}", e.getMessage());
        }
    }

    @PostMapping(value = "/chat")
    @Operation(summary = "Agent对话(SSE流式)", description = "与AI写作助手进行多轮对话，支持工具调用续接。SSE流式返回。")
    public SseEmitter chat(@RequestBody AgentChatRequestDTO request) {
        injectUserApiKey(request);
        log.info("[Agent] Chat request: skill={}, historyLen={}, hasUserKey={}",
                request.getSkillName(),
                request.getHistory() != null ? request.getHistory().size() : 0,
                request.getApiKey() != null);

        SseEmitter emitter = new SseEmitter(600000L);

        agentService.chatStream(request)
                .subscribe(
                    data -> {
                        try {
                            emitter.send(SseEmitter.event().data(data));
                        } catch (IOException e) {
                            emitter.completeWithError(e);
                        }
                    },
                    error -> {
                        log.error("[Agent SSE] Error: {}", error.getMessage());
                        emitter.completeWithError(error);
                    },
                    () -> {
                        log.info("[Agent SSE] Complete");
                        emitter.complete();
                    }
                );

        return emitter;
    }

    @GetMapping("/skills")
    @Operation(summary = "获取可用技能列表", description = "返回所有可用的Agent技能配置")
    public Result<Map<String, Object>> listSkills() {
        Map<String, Object> result = agentService.listSkills();
        return Result.success(result);
    }
}
