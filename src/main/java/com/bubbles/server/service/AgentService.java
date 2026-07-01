package com.bubbles.server.service;

import com.bubbles.pojo.dto.AgentChatRequestDTO;
import reactor.core.publisher.Flux;

import java.util.Map;

public interface AgentService {

    Flux<String> chatStream(AgentChatRequestDTO request);

    Map<String, Object> listSkills();
}
