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
    private List<Map<String, String>> history = List.of();

    private String skillName;
}
