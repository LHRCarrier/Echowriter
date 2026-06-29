package com.bubbles.server.service;

import com.bubbles.pojo.dto.PublishResultDTO;
import com.bubbles.pojo.dto.WriteFromHotRequestDTO;
import com.bubbles.pojo.dto.WriterRequestDTO;
import com.bubbles.pojo.dto.WriterResponseDTO;
import com.bubbles.pojo.vo.PublishRecordVO;
import reactor.core.publisher.Flux;

/**
 * AI撰稿服务接口
 * 定义与AI服务交互的方法
 */
public interface WriterAIService {

    /**
     * 调用AI撰写文章
     */
    WriterResponseDTO writeArticle(WriterRequestDTO request);

    /**
     * 流式调用AI撰写文章，返回SSE内容片段
     */
    Flux<String> streamArticle(WriterRequestDTO request);

    /**
     * 基于热点数据撰写文章（注入完整热点上下文）
     */
    WriterResponseDTO writeFromHot(WriteFromHotRequestDTO request);

    /**
     * 检查AI服务是否可用
     */
    boolean isServiceAvailable();

    /**
     * 获取AI服务状态信息
     */
    String getServiceStatus();

    /**
     * 发布稿件到外部平台（B站）。
     * 已实现，暂不启用——前端按钮已隐藏，取消注释即可恢复。
     * 完整链路: ArticleMapper → Python /api/bilibili/publish → Playwright → B站
     */
    PublishResultDTO publishToPlatform(Long articleId);

    /**
     * 查询稿件的发布状态。
     */
    PublishRecordVO getPublishStatus(Long articleId);
}