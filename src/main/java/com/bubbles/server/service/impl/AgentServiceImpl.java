package com.bubbles.server.service.impl;

import com.bubbles.pojo.dto.AgentChatRequestDTO;
import com.bubbles.server.service.AgentService;
import com.fasterxml.jackson.databind.ObjectMapper;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Service;
import org.springframework.web.reactive.function.client.WebClient;
import reactor.core.publisher.Flux;
import reactor.core.publisher.Mono;

import java.time.Duration;
import java.util.Collections;
import java.util.Map;

@Slf4j
@Service
public class AgentServiceImpl implements AgentService {

    private final WebClient webClient;
    private final ObjectMapper objectMapper = new ObjectMapper();

    @Value("${ai.service.base-url:http://localhost:8001}")
    private String aiServiceBaseUrl;

    @Value("${ai.service.timeout:600000}")
    private int timeout;

    public AgentServiceImpl(WebClient.Builder webClientBuilder) {
        this.webClient = webClientBuilder.build();
    }

    @Override
    public Flux<String> chatStream(AgentChatRequestDTO request) {
        String url = aiServiceBaseUrl + "/api/agent/chat";
        log.info("[Agent SSE] Chat stream: skill={}, historyLen={}",
                request.getSkillName(),
                request.getHistory() != null ? request.getHistory().size() : 0);

        return webClient.post()
                .uri(url)
                .bodyValue(request)
                .accept(MediaType.TEXT_EVENT_STREAM)
                .retrieve()
                .bodyToFlux(String.class)
                .filter(s -> !s.isEmpty())
                .map(this::passThroughSSE)
                .filter(content -> !content.isEmpty())
                .timeout(Duration.ofMillis(timeout))
                .onErrorResume(e -> {
                    log.error("[Agent SSE] Stream error: {}", e.getMessage());
                    return Flux.just("{\"type\":\"error\",\"message\":\"Stream interrupted: " + e.getMessage() + "\"}");
                });
    }

    private String passThroughSSE(String sseData) {
        try {
            String text = sseData.trim();
            if (text.startsWith("data:")) {
                text = text.substring(5).trim();
            }
            if (text.isEmpty()) {
                return "";
            }
            objectMapper.readTree(text);
            return text;
        } catch (Exception e) {
            log.warn("[Agent SSE] Parse warning: {}", e.getMessage());
            return "";
        }
    }

    @Override
    public Map<String, Object> listSkills() {
        String url = aiServiceBaseUrl + "/api/agent/skills";
        try {
            Mono<Map> mono = webClient.get()
                    .uri(url)
                    .retrieve()
                    .bodyToMono(Map.class)
                    .timeout(Duration.ofSeconds(10));
            Map result = mono.block();
            return result != null ? result : Collections.emptyMap();
        } catch (Exception e) {
            log.error("[Agent] Failed to list skills: {}", e.getMessage());
            return Map.of("skills", Collections.emptyList(), "error", e.getMessage());
        }
    }
}
