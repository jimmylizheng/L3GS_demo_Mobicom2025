import torch

if torch.cuda.is_available():
    print("✅ CUDA is available!")
    print(f"Using GPU: {torch.cuda.get_device_name(0)}")
    a = torch.randn(1000, 1000, device='cuda')
    b = torch.randn(1000, 1000, device='cuda')
    c = torch.matmul(a, b)
    print("✅ Matrix multiplication successful on GPU.")
else:
    print("❌ CUDA is NOT available.")
