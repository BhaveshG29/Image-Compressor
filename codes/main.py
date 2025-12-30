import numpy as np
import matplotlib.image as mpimg
import matplotlib.pyplot as plt
from scipy.fftpack import dct, idct
import time 

#Color Space Converstion
def imgconvert(path, imgtype):
    img = mpimg.imread(path, format=imgtype)
    img255 = (img*255.0).astype(np.float32)

    R = img255[:,:,0]
    G = img255[:, :, 1]
    B = img255[:,:,2]

    Y = 0.299*R + 0.587*G + 0.114*B
    Cb = -0.168736*R - 0.331264*G + 0.5*B + 128
    Cr = 0.5*R - 0.418688*G - 0.081312*B + 128

    return Y, Cb, Cr

#Safe-Padding To safe compiling while compressing the image
def pad_to_multiple(img, z, mode="edge"):
    """
    Pads image so H and W are multiples of 'z'
    """
    h, w = img.shape
    pad_h = (z - h % z) % z
    pad_w = (z - w % z) % z

    padded = np.pad(img,((0, pad_h), (0, pad_w)),mode=mode)
    return padded, (h, w)


#Chroma Subsampling
def subsampling(Cb, Cr):
    #4:2:0 Chroma Subsampling
    #Size of Cb & Cr ==> H/2 and W/2
    #While Size of Y same ==> H and W

    Cb, orig_shape = pad_to_multiple(Cb, 2)
    Cr, _ = pad_to_multiple(Cr, 2) #Same original Shape

    Cb_sub = 0.25 * (Cb[0::2, 0::2] + Cb[1::2, 0::2] + Cb[0::2, 1::2] + Cb[1::2, 1::2])
    Cr_sub = 0.25 * (Cr[0::2, 0::2] + Cr[1::2, 0::2] + Cr[0::2, 1::2] + Cr[1::2, 1::2])

    return Cb_sub, Cr_sub, orig_shape


#Discrete Cosine Transformation (type-2) of the YCbCr Image
def DCT(image):
    image, orig_shape = pad_to_multiple(image, 8) #Padded image

    h,w = image.shape
    dct_converted = np.zeros((h,w))

    for i in range(0, h, 8):
        for j in range(0, w, 8):
            block = image[i:i+8, j:j+8].astype(np.float64)
            block -= 128 
            result = dct(dct(block.T, norm='ortho').T, norm='ortho')
            dct_converted[i:i+8, j:j+8] = result

    return dct_converted, orig_shape


#JPEG Standard Quantization Tables
Y_quat_table = np.array([16, 11, 10, 16, 24,  40,  51,  61,
                       12, 12, 14, 19, 26,  58,  60,  55,
                       14, 13, 16, 24, 40,  57,  69,  56, #Luminance Quantization Table
                       14, 17, 22, 29, 51,  87,  80,  62,
                       18, 22, 37, 56, 68, 109, 103,  77,
                       24, 35, 55, 64, 81, 104, 113,  92,
                       49, 64, 78, 87, 103, 121, 120, 101,
                       72, 92, 95, 98, 112, 100, 103,  99]).reshape(8,8)

CbCr_quat_table = np.array([17, 18, 24, 47, 99,  99,  99,  99,
                          18, 21, 26, 66, 99,  99,  99,  99,
                          24, 26, 56, 99, 99,  99,  99,  99,
                          47, 66, 99, 99, 99,  99,  99,  99, #Chrominance Quantization Table
                          99, 99, 99, 99, 99,  99,  99,  99,
                          99, 99, 99, 99, 99,  99,  99,  99,
                          99, 99, 99, 99, 99,  99,  99,  99,
                          99, 99, 99, 99, 99,  99,  99,  99]).reshape(8,8)

#Quantization
def Quantize(img, table_type="Chrominance"):
    
    #Setting up Which Table to use
    current_table = CbCr_quat_table.copy()
    if(table_type=="Luminance"):
        current_table = Y_quat_table.copy()
    else:
        current_table = CbCr_quat_table.copy()

    m,n = img.shape
    quantized_img = np.zeros((m,n))

    for i in range(0,m,8):
        for j in range(0,n,8):
            dct_block = img[i:i+8,j:j+8].copy()
            
            QT = current_table  #Quantized Table Values, by which we have to divide
            dct_block = np.round(dct_block/QT).astype(np.int16)

            quantized_img[i:i+8,j:j+8] = dct_block

    return quantized_img



#Index of Zig-Zag Pattern 
idx = [
    (0,0), (0,1), (1,0), (2,0), (1,1), (0,2), (0,3), (1,2),
    (2,1), (3,0), (4,0), (3,1), (2,2), (1,3), (0,4), (0,5),
    (1,4), (2,3), (3,2), (4,1), (5,0), (6,0), (5,1), (4,2),
    (3,3), (2,4), (1,5), (0,6), (0,7), (1,6), (2,5), (3,4),
    (4,3), (5,2), (6,1), (7,0), (7,1), (6,2), (5,3), (4,4),
    (3,5), (2,6), (1,7), (2,7), (3,6), (4,5), (5,4), (6,3),
    (7,2), (7,3), (6,4), (5,5), (4,6), (3,7), (4,7), (5,6),
    (6,5), (7,4), (7,5), (6,6), (5,7), (6,7), (7,6), (7,7)
]

#Zig-Zag Pattern
def zigzag_ordering(img):

    zigzag_block = []

    for i in range(0,img.shape[0], 8):
        for j in range(0, img.shape[1], 8):
            block = img[i:i+8, j:j+8]
            flatten = np.array([block[u, v] for u, v in idx])
            zigzag_block.append(flatten)
    

    result = np.array(zigzag_block)
    return result


#Run Length Encoding For a Block
def RLE_BLOCK(zigzag_coeff):
    rle = []
    zero_count = 0
    
    for coeff in zigzag_coeff:
        if coeff == 0:
            zero_count += 1
            if zero_count == 16:  #JPEG max Zero_Count Considerations
                rle.append((15, 0))
                zero_count = 0
        else:
            rle.append((zero_count, int(coeff)))
            zero_count = 0
    
    rle.append((0, 0))
    
    return rle

#RLE for All the Blocks
def RLE_ALL(zigzag):
    return [RLE_BLOCK(block) for block in zigzag]


#=================Decomposing Image=================

#Run Length Decoding For a Block
def RLD_BLOCK(block):
    decoded_arr = []
    
    for (run, value) in block:
        if run == 0 and value == 0:  #End of Batch marker
            break

        decoded_arr.extend([0] * run)
        
        # Add non-zero value
        if value != 0:
            decoded_arr.append(value)
    
    # Pad with zeros to 64 elements
    while len(decoded_arr) < 64:
        decoded_arr.append(0)
    
    return np.array(decoded_arr, dtype=np.float32)

#Run Length Decoding For All The Blocks
def RLD_ALL(img):
    return [RLD_BLOCK(block) for block in img]


#Inversing the Implemented Zig-Zag Pattern on Block
def inv_zigzag(blockz):
    block = np.zeros((8, 8), dtype=np.float32)
    
    for i, (u, v) in enumerate(idx):
        block[u, v] = blockz[i]
    
    return block

def inv_zigzag_all(img):
    result = [inv_zigzag(block) for block in img]
    result = np.array(result)
   
    return result

#De-Quantization 
def Dequantize(img, table_type="Chrominance"):
    
    if table_type == "Luminance":
        table = Y_quat_table
    else:
        table = CbCr_quat_table
    
    deq_blocks = []
    for block in img:     
        deq_blocks.append(block * table)
    
    return deq_blocks

def unpad(img, orig_shape):
    h, w = orig_shape
    return img[:h, :w]

#For A Paticular Block
def IDCT_block(block):
    idct_rows = idct(block, axis=0, type=2, norm='ortho')
    idct_block = idct(idct_rows, axis=1, type=2, norm='ortho')
    
    #Add back level shift
    idct_block += 128
    
    return idct_block

#For All Blocks
def IDCT_ALL(img):
    
    return np.array([IDCT_block(block) for block in img])

def reconstruct_img(blocks, h, w):
    img = np.zeros((h, w), dtype=np.float32)
    
    block_idx = 0
    for i in range(0, h, 8):
        for j in range(0, w, 8):
            img[i:i+8, j:j+8] = blocks[block_idx]
            block_idx += 1
    
    return img

def unsample(Cb, Cr, h, w):
    
    Cb_full = np.repeat(np.repeat(Cb, 2, axis=0), 2, axis=1) #H/2 && W/2 conveting to H && W Size By repeating Elements
    Cr_full = np.repeat(np.repeat(Cr, 2, axis=0), 2, axis=1)
    
    # Crop to exact size (handle odd dimensions)
    Cb_full = Cb_full[:h, :w]
    Cr_full = Cr_full[:h, :w]
    
    return Cb_full, Cr_full

def inv_convert(Y, Cb, Cr):
    
    #Removing offset from Cb/Cr
    Cb_off = Cb - 128
    Cr_off = Cr - 128
    
    #Converstion
    R = Y + 1.402 * Cr_off
    G = Y - 0.344 * Cb_off - 0.714*Cr_off
    B = Y + 1.772 * Cb_off
    
    #Clipping to [0, 255] range so that Matplotlib can Save the picture properly 
    R = np.clip(R, 0, 255)
    G = np.clip(G, 0, 255)
    B = np.clip(B, 0, 255)
    
    #Stack into RGB image
    rgb_img = np.stack([R, G, B], axis=2)
    
    return rgb_img.astype(np.uint8)



def decompose(RLE_Y, RLE_Cb, RLE_Cr, Y_pad_shape, Y_orig_shape,Cb_pad_shape, Cb_orig_shape,Cr_pad_shape, Cr_orig_shape):
    
    RLD_Y = RLD_ALL(RLE_Y)
    RLD_Cb = RLD_ALL(RLE_Cb)
    RLD_Cr = RLD_ALL(RLE_Cr)
    
    rev_quant_Y = inv_zigzag_all(RLD_Y)
    rev_quant_Cb = inv_zigzag_all(RLD_Cb)
    rev_quant_Cr = inv_zigzag_all(RLD_Cr)
    
    deq_Y = Dequantize(rev_quant_Y, "Luminance")
    deq_Cb = Dequantize(rev_quant_Cb)
    deq_Cr = Dequantize(rev_quant_Cr)
    
    IDCT_Y = IDCT_ALL(deq_Y)
    IDCT_Cb = IDCT_ALL(deq_Cb)
    IDCT_Cr = IDCT_ALL(deq_Cr)

    hY_pad, wY_pad = Y_pad_shape
    re_Y = reconstruct_img(IDCT_Y, hY_pad, wY_pad)

    hCb_pad, wCb_pad = Cb_pad_shape
    re_Cb = reconstruct_img(IDCT_Cb, hCb_pad, wCb_pad)

    hCr_pad, wCr_pad = Cr_pad_shape
    re_Cr = reconstruct_img(IDCT_Cr, hCr_pad, wCr_pad)

    # re_Y = reconstruct_img(IDCT_Y, h_img, w_img)
    # re_Cb = reconstruct_img(IDCT_Cb, h_img//2, w_img//2)
    # re_Cr = reconstruct_img(IDCT_Cr, h_img//2, w_img//2)

    re_Y  = unpad(re_Y,  Y_orig_shape)
    re_Cb = unpad(re_Cb, Cb_orig_shape)
    re_Cr = unpad(re_Cr, Cr_orig_shape)

    Cb_full, Cr_full = unsample(re_Cb, re_Cr, Y_orig_shape[0], Y_orig_shape[1])
    
    compressed_img = inv_convert(re_Y, Cb_full, Cr_full)

    return compressed_img
    
def saveimg(img, output_path):
    plt.imsave(output_path, img)


#==========================Image Loaders===================================

def Kodak_IMAGES():
    start = time.time() 
    for x in range(1,25):
        print(f"Compressing {x}.png ...")
        input_path = f"../inputs/Kodak_True_Color_Images/{x}.png"
        output_path = f"../outputs/Kodak_True_Color_Images/{x}.jpg"
                
        compressor(input_path, "PNG", output_path)

    end = time.time() - start
    print(f"\nTime Taken = {end:.3f} seconds")


def custom_images(path):
    start = time.time()
    imgtype = "BMP"
    input_path = "../inputs/" + path
    output_path = "../outputs/image.jpg"
    
    compressor(input_path, imgtype, output_path)

    end = time.time() - start
    print(f"\nTime Taken = {end:.3f} seconds") 


#================Metric===================
def PNSR(real, compressed):
    real = real.astype(np.float32)
    compressed = compressed.astype(np.float32)
    
    #Mean Squared Error
    mse = np.mean((real - compressed) ** 2)
    
    if mse == 0:
        return 100  # Perfect match
    
    #PSNR
    max_pixel = 255.0
    psnr = 10 * np.log10(max_pixel**2 / np.sqrt(mse))
    
    return psnr



#===========Acutal Compressor Work-Flow================

def compressor(input_path, imgtype, output_path):
    Y, Cb, Cr = imgconvert(input_path, imgtype)
    Cb_sub, Cr_sub, _ = subsampling(Cb, Cr)
    
    Cb_pad, Cb_orig_shape = pad_to_multiple(Cb_sub, 8)
    Cr_pad, Cr_orig_shape = pad_to_multiple(Cr_sub, 8)

    Y_pad, Y_orig_shape = pad_to_multiple(Y, 8)
    #h_pad, w_pad = Y_pad.shape


    dct_Y, _ = DCT(Y_pad)      
    dct_Cb, _ = DCT(Cb_pad) 
    dct_Cr, _ = DCT(Cr_pad) 
    
    #print("OG:\n",dct_Y[0:9, 0:9],"\n\n")

    quant_Y = Quantize(dct_Y, "Luminance")
    quant_Cb = Quantize(dct_Cb)
    quant_Cr = Quantize(dct_Cr)
   
    zig_Y = zigzag_ordering(quant_Y)
    zig_Cb = zigzag_ordering(quant_Cb)
    zig_Cr = zigzag_ordering(quant_Cr)
    
    RLE_Y = RLE_ALL(zig_Y)
    RLE_Cb = RLE_ALL(zig_Cb)
    RLE_Cr = RLE_ALL(zig_Cr)
    
    final_img = decompose(RLE_Y, RLE_Cb, RLE_Cr, Y_pad.shape, Y_orig_shape, Cb_pad.shape, Cb_orig_shape, Cr_pad.shape, Cr_orig_shape)


    real_img = mpimg.imread(input_path)
    Quality = PNSR(real_img, final_img)
    print(f"PSNR = {Quality}dB\n")

    saveimg(final_img, output_path)

def main():
    print("Types of Image you can Test:")
    print("Custom | Kodak_True_Color_Images\n")

    image = input("Enter Image Type:")
    
    if(image == "Kodak_True_Color_Images" or image == "Kodak" or image == "kodak" or image == "k" or image == "K"):
        Kodak_IMAGES()

    elif(image=="Custom" or image == "C" or image == "c"):
        path = input("Enter Image Name:")
        custom_images(path)
    
    else:
        print("Error")


if __name__ == "__main__":
    main()

