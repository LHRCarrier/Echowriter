package com.bubbles.server.service.impl;

import com.bubbles.pojo.dto.PublishResultDTO;
import com.bubbles.pojo.dto.WriteFromHotRequestDTO;
import com.bubbles.pojo.dto.WriterRequestDTO;
import com.bubbles.pojo.dto.WriterResponseDTO;
import com.bubbles.pojo.entity.Article;
import com.bubbles.pojo.entity.PublishRecord;
import com.bubbles.pojo.vo.PublishRecordVO;
import com.bubbles.server.mapper.ArticleCategoryMapper;
import com.bubbles.server.mapper.ArticleMapper;
import com.bubbles.server.mapper.PublishRecordMapper;
import com.bubbles.server.service.WriterAIService;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.BeanUtils;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Service;
import org.springframework.web.reactive.function.client.WebClient;
import reactor.core.publisher.Flux;
import reactor.core.publisher.Mono;

import java.time.Duration;
import java.time.LocalDateTime;
import java.util.Collections;
import java.util.Map;

/**
 * AI撰稿服务实现类
 * 通过REST API调用Python AI服务
 */
@Slf4j
@Service
public class WriterAIServiceImpl implements WriterAIService {

    private final WebClient webClient;

    @Autowired
    private ArticleMapper articleMapper;

    @Autowired
    private ArticleCategoryMapper articleCategoryMapper;

    @Autowired
    private PublishRecordMapper publishRecordMapper;

    @Value("${ai.service.base-url:http://localhost:8001}")
    private String aiServiceBaseUrl;

    @Value("${ai.service.timeout:600000}")
    private int timeout;
    
    public WriterAIServiceImpl(WebClient.Builder webClientBuilder) {
        this.webClient = webClientBuilder.build();
    }
    
    @Override
    public WriterResponseDTO writeArticle(WriterRequestDTO request) {
        long start = System.currentTimeMillis();
        log.info("[调用链-1/4] Spring→Python 开始撰稿: topic={}, length={}, style={}, audience={}, refs={}",
                request.getTopic(), request.getLength(), request.getStyle(), request.getAudience(),
                request.getReferences() != null ? request.getReferences().size() : 0);

        try {
            String url = aiServiceBaseUrl + "/api/writer/write";
            log.info("[调用链-2/4] POST {} (timeout={}ms)", url, timeout);

            Mono<WriterResponseDTO> responseMono = webClient.post()
                    .uri(url)
                    .bodyValue(request)
                    .retrieve()
                    .bodyToMono(WriterResponseDTO.class)
                    .timeout(Duration.ofMillis(timeout));

            WriterResponseDTO response = responseMono.block();

            long elapsed = System.currentTimeMillis() - start;
            if (response != null) {
                log.info("[调用链-3/4] Python返回成功: articleId={}, title={}, contentLen={}, model={}, elapsed={}ms",
                        response.getArticleId(), response.getTitle(),
                        response.getContent() != null ? response.getContent().length() : 0,
                        response.getModelUsed(), elapsed);
            } else {
                log.warn("[调用链-3/4] Python返回null, elapsed={}ms", elapsed);
            }
            return response;

        } catch (Exception e) {
            long elapsed = System.currentTimeMillis() - start;
            log.error("[调用链-3/4] Python调用失败, elapsed={}ms, error={}", elapsed, e.getMessage());
            return generateMockResponse(request.getTopic());
        }
    }
    
    @Override
    public Flux<String> streamArticle(WriterRequestDTO request) {
        String url = aiServiceBaseUrl + "/api/writer/write/stream";
        log.info("[SSE流式] 开始流式撰稿: topic={}, length={}, style={}, useKnowledge={}",
                request.getTopic(), request.getLength(), request.getStyle(), request.getUseKnowledge());

        return webClient.post()
                .uri(url)
                .bodyValue(request)
                .accept(MediaType.TEXT_EVENT_STREAM)
                .retrieve()
                .bodyToFlux(String.class)
                .filter(s -> !s.isEmpty())
                .map(this::extractContentFromSSE)
                .filter(content -> !content.isEmpty())
                .map(content -> {
                    try {
                        return new ObjectMapper().writeValueAsString(
                                java.util.Map.of("c", content));
                    } catch (Exception e) {
                        return "\"" + content.replace("\n\n", "\n \n") + "\"";
                    }
                })
                .timeout(Duration.ofMillis(timeout))
                .onErrorResume(e -> {
                    log.error("[SSE流式] 传输中断: {}", e.getMessage());
                    return Flux.just("{\"c\":\"[流式传输中断: " + e.getMessage() + "]\"}");
                })
                .concatWith(Flux.just("{\"c\":\"[DONE]\"}"));
    }

    /**
     * 从完整的SSE消息中提取文章内容。
     * Python端格式: data: {"content": "文章片段..."}\n\n
     * WebClient已剥离SSE外层协议，此处只解析JSON提取content。
     */
    private String extractContentFromSSE(String sseData) {
        try {
            String text = sseData.trim();
            if (text.startsWith("data:")) {
                text = text.substring(5).trim();
            }
            if (text.isEmpty()) {
                return "";
            }
            // 尝试JSON解析（Python端将内容包裹在JSON中）
            if (text.startsWith("{")) {
                JsonNode node = new ObjectMapper().readTree(text);
                JsonNode content = node.get("content");
                return content != null ? content.asText() : "";
            }
            // 兜底：纯文本直接使用
            return text;
        } catch (Exception e) {
            log.warn("[SSE流式] 解析异常: {}", e.getMessage());
            return "";
        }
    }

    @Override
    public WriterResponseDTO writeFromHot(WriteFromHotRequestDTO request) {
        long start = System.currentTimeMillis();
        log.info("[调用链-1/4] Spring→Python 热点撰稿: title={}, score={}, partition={}, descLen={}",
                request.getTitle(), request.getHotScore(), request.getPartition(),
                request.getDescription() != null ? request.getDescription().length() : 0);

        try {
            String url = aiServiceBaseUrl + "/api/writer/write-from-hot";
            log.info("[调用链-2/4] POST {} (timeout={}ms)", url, timeout);

            Mono<WriterResponseDTO> responseMono = webClient.post()
                    .uri(url)
                    .bodyValue(request)
                    .retrieve()
                    .bodyToMono(WriterResponseDTO.class)
                    .timeout(Duration.ofMillis(timeout));

            WriterResponseDTO response = responseMono.block();

            long elapsed = System.currentTimeMillis() - start;
            if (response != null) {
                log.info("[调用链-3/4] Python热点撰稿返回: articleId={}, title={}, contentLen={}, model={}, elapsed={}ms",
                        response.getArticleId(), response.getTitle(),
                        response.getContent() != null ? response.getContent().length() : 0,
                        response.getModelUsed(), elapsed);
            } else {
                log.warn("[调用链-3/4] Python热点撰稿返回null, elapsed={}ms", elapsed);
            }
            return response;

        } catch (Exception e) {
            long elapsed = System.currentTimeMillis() - start;
            log.error("[调用链-3/4] Python热点撰稿失败, elapsed={}ms, error={}", elapsed, e.getMessage());
            WriterRequestDTO fallbackReq = WriterRequestDTO.builder()
                    .topic(request.getTitle())
                    .length(request.getLength() != null ? request.getLength() : 800)
                    .style(request.getStyle() != null ? request.getStyle() : "neutral")
                    .audience(request.getAudience() != null ? request.getAudience() : "general")
                    .generateSummary(request.getGenerateSummary() != null ? request.getGenerateSummary() : true)
                    .build();
            return writeArticle(fallbackReq);
        }
    }

    @Override
    public boolean isServiceAvailable() {
        try {
            String url = aiServiceBaseUrl + "/health";
            
            Mono<String> responseMono = webClient.get()
                    .uri(url)
                    .retrieve()
                    .bodyToMono(String.class)
                    .timeout(Duration.ofSeconds(5));
            
            String response = responseMono.block();
            return response != null && response.contains("running");
            
        } catch (Exception e) {
            log.warn("AI服务不可用: {}", e.getMessage());
            return false;
        }
    }
    
    @Override
    public String getServiceStatus() {
        if (isServiceAvailable()) {
            return "AI服务运行正常";
        } else {
            return "AI服务不可用，使用Mock模式";
        }
    }
    
    @Override
    public PublishResultDTO publishToPlatform(Long articleId) {
        log.info("[B站发布] 开始发布稿件: articleId={}", articleId);

        Article article = articleMapper.getById(articleId);
        if (article == null) {
            return PublishResultDTO.builder()
                    .success(false).message("稿件不存在").build();
        }
        if (!"已发布".equals(article.getState())) {
            return PublishResultDTO.builder()
                    .success(false).message("只有已发布的稿件才能推送到B站，当前状态: " + article.getState()).build();
        }
        if (article.getPlatform() != null && !"bilibili".equals(article.getPlatform())) {
            return PublishResultDTO.builder()
                    .success(false).message("该稿件平台为 " + article.getPlatform() + "，不是B站稿件").build();
        }

        // 查找分类名称
        String categoryName = "生活";
        if (article.getCategoryId() != null) {
            String name = articleCategoryMapper.findNameById(article.getCategoryId());
            if (name != null && !name.isEmpty()) {
                categoryName = name;
            }
        }

        // 写入 publishing 记录
        PublishRecord record = PublishRecord.builder()
                .articleId(articleId)
                .platform("bilibili")
                .publishStatus("publishing")
                .createdAt(LocalDateTime.now())
                .build();
        publishRecordMapper.insert(record);
        log.info("[B站发布] 已创建发布记录: recordId={}", record.getId());

        try {
            String url = aiServiceBaseUrl + "/api/bilibili/publish";
            Map<String, Object> body = Map.of(
                    "title", article.getTitle() != null ? article.getTitle() : "",
                    "content", article.getContent() != null ? article.getContent() : "",
                    "category", categoryName,
                    "tags", Collections.emptyList(),
                    "original", true,
                    "ai_assisted", true,
                    "headless", false
            );
            log.info("[B站发布] POST {} title={}, category={}", url, body.get("title"), categoryName);

            String responseJson = webClient.post()
                    .uri(url)
                    .bodyValue(body)
                    .retrieve()
                    .bodyToMono(String.class)
                    .timeout(Duration.ofSeconds(120))
                    .block();

            log.info("[B站发布] Python响应: {}", responseJson);

            JsonNode resp = new ObjectMapper().readTree(responseJson);
            boolean success = resp.path("success").asBoolean();
            String extUrl = resp.path("url").asText("");
            String extArticleId = resp.path("article_id").asText("");
            String message = resp.path("message").asText("");

            record.setPublishStatus(success ? "success" : "failed");
            record.setExternalUrl(extUrl);
            record.setExternalArticleId(extArticleId);
            record.setPublishTime(LocalDateTime.now());
            if (!success) {
                record.setErrorMessage(message);
            }
            publishRecordMapper.update(record);

            log.info("[B站发布] 结果: success={}, articleId={}, url={}", success, extArticleId, extUrl);
            return PublishResultDTO.builder()
                    .success(success).url(extUrl).articleId(extArticleId).message(message).build();

        } catch (Exception e) {
            log.error("[B站发布] 调用失败: {}", e.getMessage());
            record.setPublishStatus("failed");
            record.setErrorMessage("调用AI服务失败: " + e.getMessage());
            record.setPublishTime(LocalDateTime.now());
            publishRecordMapper.update(record);

            return PublishResultDTO.builder()
                    .success(false)
                    .message("发布失败: " + e.getMessage())
                    .build();
        }
    }

    @Override
    public PublishRecordVO getPublishStatus(Long articleId) {
        PublishRecord record = publishRecordMapper.findLatestByArticleId(articleId);
        if (record == null) {
            return null;
        }
        PublishRecordVO vo = new PublishRecordVO();
        BeanUtils.copyProperties(record, vo);
        return vo;
    }

    /**
     * 生成Mock响应数据
     * 当AI服务不可用时使用
     * 
     * @param topic 话题
     * @return Mock响应
     */
    private WriterResponseDTO generateMockResponse(String topic) {
        log.info("AI服务不可用，返回Mock响应");
        
        String content = String.format("""
                # %s
                
                ## 引言
                
                随着时代的发展，%s已经成为人们关注的重要话题。本文将从多个角度深入探讨%s的相关内容，帮助读者全面了解这一领域的最新动态。
                
                ## 发展现状
                
                目前，%s领域正处于快速发展阶段。相关技术不断进步，应用场景日益广泛。越来越多的企业和机构开始重视%s的研究和应用，推动了整个行业的发展。
                
                ## 主要挑战
                
                尽管%s取得了显著进展，但仍然面临一些挑战。例如，技术瓶颈、人才短缺、市场竞争激烈等问题都需要得到妥善解决。
                
                ## 未来展望
                
                展望未来，%s有着广阔的发展前景。随着技术的不断突破和市场的逐步成熟，相信%s将在更多领域发挥重要作用，为社会发展做出更大贡献。
                
                ## 结语
                
                总之，%s是一个充满机遇和挑战的领域。我们需要持续关注其发展动态，积极探索创新应用，以适应不断变化的市场需求。
                
                ---
                
                *本文由AI撰稿系统自动生成（Mock模式）*
                """, topic, topic, topic, topic, topic, topic, topic, topic, topic);
        
        return WriterResponseDTO.builder()
                .articleId("mock-" + System.currentTimeMillis())
                .title(topic)
                .content(content)
                .summary(String.format("本文围绕「%s」话题展开，探讨了其发展现状、面临挑战及未来展望。", topic))
                .generatedAt(java.time.LocalDateTime.now())
                .modelUsed("mock")
                .build();
    }
}