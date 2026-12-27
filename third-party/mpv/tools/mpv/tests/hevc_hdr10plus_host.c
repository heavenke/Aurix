/* Host contract tests for the production selective filter, with controlled CBS/allocator failures. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { SEI_TYPE_USER_DATA_REGISTERED_ITU_T_T35 = 4, HEVC_NAL_SEI_PREFIX = 39,
    HEVC_NAL_SEI_SUFFIX = 40, AV_CODEC_ID_HEVC = 173, AV_PKT_DATA_ENCRYPTION_INFO = 25, AV_LOG_INFO = 32 };
#define FF_ARRAY_ELEMS(a) (sizeof(a) / sizeof((a)[0]))
typedef unsigned CodedBitstreamUnitType;
typedef struct { uint8_t itu_t_t35_country_code, itu_t_t35_country_code_extension_byte;
    uint8_t *data, *data_ref; size_t data_length; } SEIRawUserDataRegistered;
typedef struct { unsigned payload_type; void *payload; int identity; } SEIRawMessage;
typedef struct { SEIRawMessage *messages; int nb_messages; } SEIRawMessageList;
typedef struct { SEIRawMessageList message_list; } H265RawSEI;
typedef struct { int type; void *content; int identity; } CodedBitstreamUnit;
typedef struct { CodedBitstreamUnit *units; int nb_units; } CodedBitstreamFragment;
typedef struct { const CodedBitstreamUnitType *decompose_unit_types; size_t nb_decompose_unit_types; } CodedBitstreamContext;
typedef struct { uint8_t *data; int size; int64_t pts, dts, duration; int flags;
    void *side_data; int side_data_elems; } AVPacket;
static CodedBitstreamContext context;
static CodedBitstreamFragment fixture;
static int init_fails, read_fails, allocation_fails, reference_fails, write_fails;
static int reads, writes, reports, resets, support_result, support_queries, fallback_events;
static void ff_cbs_sei_delete_message(SEIRawMessageList *list, int at) {
    memmove(list->messages + at, list->messages + at + 1, (--list->nb_messages - at) * sizeof(*list->messages));
}
static void ff_cbs_delete_unit(CodedBitstreamFragment *f, int at) {
    memmove(f->units + at, f->units + at + 1, (--f->nb_units - at) * sizeof(*f->units));
}
static void ff_cbs_fragment_reset(CodedBitstreamFragment *f) { memset(f, 0, sizeof(*f)); resets++; }
static void ff_cbs_fragment_free(CodedBitstreamFragment *f) { ff_cbs_fragment_reset(f); }
static void ff_cbs_close(CodedBitstreamContext **ctx) { *ctx = NULL; }
static int ff_cbs_init(CodedBitstreamContext **ctx, int codec, void *log) {
    (void)log; assert(codec == AV_CODEC_ID_HEVC); *ctx = init_fails ? NULL : &context; return init_fails ? -1 : 0;
}
static int ff_cbs_read_packet(CodedBitstreamContext *ctx, CodedBitstreamFragment *f, AVPacket *p) {
    (void)p; assert(ctx->nb_decompose_unit_types == 2); *f = fixture; reads++; return read_fails ? -1 : 0;
}
static void *av_packet_side_data_get(void *data, int count, int type) {
    assert(type == AV_PKT_DATA_ENCRYPTION_INFO); return count ? data : NULL;
}
static AVPacket *av_packet_alloc(void) { return allocation_fails ? NULL : calloc(1, sizeof(AVPacket)); }
static int av_packet_ref(AVPacket *dest, const AVPacket *src) {
    if (reference_fails) return -1;
    *dest = *src; dest->data = malloc(src->size); assert(dest->data); memcpy(dest->data, src->data, src->size); return 0;
}
static void av_packet_unref(AVPacket *p) { free(p->data); memset(p, 0, sizeof(*p)); }
static void av_packet_move_ref(AVPacket *dest, AVPacket *src) { *dest = *src; memset(src, 0, sizeof(*src)); }
static void av_packet_free(AVPacket **p) { if (*p) { av_packet_unref(*p); free(*p); } *p = NULL; }
static int ff_cbs_write_packet(CodedBitstreamContext *ctx, AVPacket *p, CodedBitstreamFragment *f) {
    (void)ctx; assert(f->nb_units); writes++;
    free(p->data); p->data = malloc(3); assert(p->data); memcpy(p->data, "new", 3); p->size = 3;
    if (write_fails) { p->pts = -999; p->side_data = NULL; p->side_data_elems = 0; return -1; }
    return 0;
}
static void av_log(void *ctx, int level, const char *format, ...) { (void)ctx; (void)format; assert(level == AV_LOG_INFO); reports++; }
#include "../hevc_hdr10plus.inc"

int aurora_mpv_android_hdr10plus_support(const char *codec) {
    assert(!strcmp(codec, "test.hardware.hevc")); support_queries++; return support_result;
}
void aurora_mpv_android_hdr10plus_fallback(int64_t client, int64_t epoch) {
    assert(client == 7 && epoch == 9); fallback_events++;
}

static uint8_t hdr[] = {0, 0x3c, 0, 1, 4, 1, 0, 0, 1};
static SEIRawUserDataRegistered registered(void) { return (SEIRawUserDataRegistered){0xb5, 0, hdr, NULL, sizeof(hdr)}; }

int main(void) {
    int checks = 0;
    SEIRawUserDataRegistered t35 = registered();
    SEIRawMessage message = {4, &t35, 5};
    assert(aurora_is_hdr10plus(&message)); checks++;
    // Every incomplete signature and every alternative country/provider/application is retained.
    for (size_t n = 0; n < 6; n++) { t35.data_length = n; assert(!aurora_is_hdr10plus(&message)); checks++; }
    t35 = registered();
    for (int i = 0; i < 6; i++) { uint8_t previous = hdr[i]; hdr[i] ^= 0x80; assert(!aurora_is_hdr10plus(&message)); hdr[i] = previous; checks++; }
    hdr[5] = 0; assert(aurora_is_hdr10plus(&message)); hdr[5] = 1; checks++;
    t35.itu_t_t35_country_code = 0; assert(!aurora_is_hdr10plus(&message)); t35 = registered(); checks++;
    t35.data = NULL; assert(!aurora_is_hdr10plus(&message)); t35 = registered(); checks++;
    message.payload = NULL; assert(!aurora_is_hdr10plus(&message)); message.payload = &t35; checks++;
    message.payload_type = 5; assert(!aurora_is_hdr10plus(&message)); message.payload_type = 4; checks++;

    SEIRawMessage mixed_messages[] = {{137, hdr, 1}, message, {144, hdr, 3}, {5, hdr, 4}};
    SEIRawMessage suffix_message[] = {message};
    H265RawSEI mixed = {{mixed_messages, 4}}, suffix = {{suffix_message, 1}};
    CodedBitstreamUnit mixed_units[] = {{39, &mixed, 20}, {1, NULL, 21}, {40, &suffix, 22}, {33, NULL, 23}};
    CodedBitstreamFragment mixed_fragment = {mixed_units, 4};
    assert(aurora_remove_hdr10plus(&mixed_fragment) == 2);
    assert(mixed_fragment.nb_units == 3 && mixed.message_list.nb_messages == 3);
    assert(mixed_messages[0].identity == 1 && mixed_messages[1].identity == 3 && mixed_messages[2].identity == 4);
    assert(mixed_units[1].identity == 21 && mixed_units[2].identity == 23);
    assert(aurora_remove_hdr10plus(&mixed_fragment) == 0); checks += 5;

    // End-to-end wrapper: failures must leave input bytes, timing, flags and side data unchanged.
    for (int scenario = 0; scenario < 9; scenario++) {
        init_fails = scenario == 1; read_fails = scenario == 2; allocation_fails = scenario == 3;
        reference_fails = scenario == 4; write_fails = scenario == 5;
        reads = writes = reports = resets = 0;
        AuroraHdr10PlusFilter filter = {0};
        SEIRawMessage messages[] = {message}; H265RawSEI sei = {{messages, 1}};
        CodedBitstreamUnit units[] = {{39, &sei, 1}, {1, NULL, 2}};
        fixture = (CodedBitstreamFragment){units, scenario == 7 ? 1 : 2};
        if (scenario == 8) messages[0].payload_type = 137;
        AVPacket packet = {malloc(8), 8, 100, 90, 10, 3, hdr, scenario == 6 ? 1 : 0};
        memcpy(packet.data, "original", 8);
        aurora_hdr10plus_filter_packet(&filter, NULL, &packet);
        assert(packet.pts == 100 && packet.dts == 90 && packet.duration == 10 && packet.flags == 3);
        assert(packet.side_data == hdr && packet.side_data_elems == (scenario == 6 ? 1 : 0));
        if (!scenario) { assert(packet.size == 3 && !memcmp(packet.data, "new", 3) && reports == 1); }
        else { assert(packet.size == 8 && !memcmp(packet.data, "original", 8) && reports == 0); }
        if (scenario == 6) assert(reads == 0 && writes == 0);
        if (scenario == 7 || scenario == 8) assert(writes == 0);
        av_packet_unref(&packet); aurora_hdr10plus_filter_close(&filter); checks += 4;
    }
    init_fails = read_fails = allocation_fails = reference_fails = write_fails = 0;
    for (int support = -1; support <= 1; support++) {
        support_result = support; support_queries = fallback_events = 0;
        AuroraHdr10PlusFilter filter = {0};
        for (int attempt = 0; attempt < 2; attempt++) {
            SEIRawMessage messages[] = {message}; H265RawSEI sei = {{messages, 1}};
            CodedBitstreamUnit units[] = {{39, &sei, 1}, {1, NULL, 2}};
            fixture = (CodedBitstreamFragment){units, 2};
            AVPacket packet = {malloc(sizeof(hdr) + 1), sizeof(hdr) + 1, 100, 90, 10, 3, NULL, 0};
            packet.data[0] = 0xb5; memcpy(packet.data + 1, hdr, sizeof(hdr));
            aurora_hdr10plus_compat_packet(&filter, NULL, "test.hardware.hevc", 7, 9, &packet);
            assert(packet.size == (support == 0 ? 3 : (int)sizeof(hdr) + 1));
            assert(support_queries == 1 && fallback_events == (support == 0 ? 1 : 0));
            av_packet_unref(&packet); checks += 2;
        }
        aurora_hdr10plus_filter_close(&filter);
    }
    printf("HDR10+ selective metadata, capability and transactional contracts: %d checks PASS\n", checks);
    return 0;
}
