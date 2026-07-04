package com.bubbles.pojo.dto;

import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

import java.util.List;
import java.util.Map;

@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class AgentChatRequestDTO {

    private Map<String, Object> article;

    private String message;

    @Builder.Default
    private List<Map<String, Object>> history = List.of();

    private String skillName;

    // User API key overrides — populated by controller from user_api_key table
    private String apiKey;
    private String baseUrl;
    private String model;
}
