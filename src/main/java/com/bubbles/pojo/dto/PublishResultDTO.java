package com.bubbles.pojo.dto;

import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class PublishResultDTO {
    private boolean success;
    private String url;
    private String articleId;
    private String message;
}
