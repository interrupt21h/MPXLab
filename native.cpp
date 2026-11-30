// Optional native polyphase accumulation, interleaved complex float32 ABI.
#include <cstddef>
extern "C" void pfb_accumulate(const float* z, const float* h, const long long* indices,
                               float* out, std::size_t count, std::size_t M, std::size_t L) {
    for (std::size_t i=0;i<count;++i) {
        const std::size_t n=static_cast<std::size_t>(indices[i])+L-1;
        for (std::size_t k=0;k<M;++k) {
            float re=0,im=0;
            for (std::size_t j=k;j<L;j+=M) {
                re+=h[j]*z[2*(n-j)]; im+=h[j]*z[2*(n-j)+1];
            }
            out[2*(i*M+k)]=re;out[2*(i*M+k)+1]=im;
        }
    }
}
