#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <vulkan/vulkan.h>

#define CHECK(expr) do { if (!(expr)) { fprintf(stderr, "failed: %s\n", #expr); return 1; } } while (0)
#define VK(expr) do { VkResult result = (expr); if (result != VK_SUCCESS) { \
  fprintf(stderr, "%s returned %d\n", #expr, result); return 1; } } while (0)

int main(int argc, char **argv)
{
    bool robust2 = argc == 2 && strcmp(argv[1], "--robust2") == 0;
    CHECK(argc == 1 || robust2);
    VkApplicationInfo app = {.sType = VK_STRUCTURE_TYPE_APPLICATION_INFO, .apiVersion = VK_API_VERSION_1_2};
    VkInstanceCreateInfo instance_create = {.sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO, .pApplicationInfo = &app};
    VkInstance instance;
    VK(vkCreateInstance(&instance_create, NULL, &instance));
    uint32_t count = 1;
    VkPhysicalDevice gpu;
    VK(vkEnumeratePhysicalDevices(instance, &count, &gpu));
    CHECK(count == 1);

    VkPhysicalDeviceDescriptorBufferPropertiesEXT descriptors = {
        .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_DESCRIPTOR_BUFFER_PROPERTIES_EXT,
    };
    VkPhysicalDeviceProperties2 props = {.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2, .pNext = &descriptors};
    vkGetPhysicalDeviceProperties2(gpu, &props);
    CHECK(strstr(props.properties.deviceName, "830") != NULL);
    CHECK(descriptors.storageBufferDescriptorSize == 320);
    CHECK(descriptors.robustStorageBufferDescriptorSize == 320);
    printf("%s storage and robust storage descriptors are %zu bytes\n",
           props.properties.deviceName, descriptors.storageBufferDescriptorSize);

    uint32_t queue_count = 0;
    vkGetPhysicalDeviceQueueFamilyProperties(gpu, &queue_count, NULL);
    CHECK(queue_count > 0 && queue_count <= 16);
    VkQueueFamilyProperties families[16];
    vkGetPhysicalDeviceQueueFamilyProperties(gpu, &queue_count, families);
    uint32_t family = 0;
    while (family < queue_count && !(families[family].queueFlags & VK_QUEUE_COMPUTE_BIT))
        family++;
    CHECK(family < queue_count);
    float priority = 1;
    VkDeviceQueueCreateInfo queue_create = {
        .sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO, .queueFamilyIndex = family,
        .queueCount = 1, .pQueuePriorities = &priority,
    };
    VkPhysicalDeviceRobustness2FeaturesKHR robustness_features = {
        .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_ROBUSTNESS_2_FEATURES_KHR,
        .robustBufferAccess2 = VK_TRUE,
    };
    VkPhysicalDeviceDescriptorBufferFeaturesEXT descriptor_features = {
        .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_DESCRIPTOR_BUFFER_FEATURES_EXT,
        .pNext = robust2 ? &robustness_features : NULL,
        .descriptorBuffer = VK_TRUE,
    };
    VkPhysicalDeviceVulkan12Features vulkan_features = {
        .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES, .pNext = &descriptor_features,
        .bufferDeviceAddress = VK_TRUE,
    };
    VkPhysicalDeviceFeatures features = {.robustBufferAccess = robust2};
    const char *ext[] = {VK_EXT_DESCRIPTOR_BUFFER_EXTENSION_NAME, VK_KHR_ROBUSTNESS_2_EXTENSION_NAME};
    VkDeviceCreateInfo device_create = {
        .sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO, .pNext = &vulkan_features, .queueCreateInfoCount = 1,
        .pQueueCreateInfos = &queue_create, .enabledExtensionCount = robust2 ? 2 : 1,
        .ppEnabledExtensionNames = ext, .pEnabledFeatures = &features,
    };
    VkDevice device;
    VK(vkCreateDevice(gpu, &device_create, NULL, &device));
    PFN_vkGetDescriptorEXT get_descriptor = (PFN_vkGetDescriptorEXT)vkGetDeviceProcAddr(device, "vkGetDescriptorEXT");
    PFN_vkGetDescriptorSetLayoutBindingOffsetEXT get_offset =
        (PFN_vkGetDescriptorSetLayoutBindingOffsetEXT)vkGetDeviceProcAddr(device, "vkGetDescriptorSetLayoutBindingOffsetEXT");
    CHECK(get_descriptor && get_offset);

    VkBufferCreateInfo buffer_create = {
        .sType = VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO, .size = 4096,
        .usage = VK_BUFFER_USAGE_STORAGE_BUFFER_BIT | VK_BUFFER_USAGE_SHADER_DEVICE_ADDRESS_BIT,
    };
    VkBuffer buffer;
    VK(vkCreateBuffer(device, &buffer_create, NULL, &buffer));
    VkMemoryRequirements requirements;
    vkGetBufferMemoryRequirements(device, buffer, &requirements);
    CHECK(requirements.memoryTypeBits);
    VkMemoryAllocateFlagsInfo alloc_flags = {
        .sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_FLAGS_INFO, .flags = VK_MEMORY_ALLOCATE_DEVICE_ADDRESS_BIT,
    };
    VkMemoryAllocateInfo alloc = {
        .sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, .pNext = &alloc_flags,
        .allocationSize = requirements.size, .memoryTypeIndex = __builtin_ctz(requirements.memoryTypeBits),
    };
    VkDeviceMemory memory;
    VK(vkAllocateMemory(device, &alloc, NULL, &memory));
    VK(vkBindBufferMemory(device, buffer, memory, 0));
    VkBufferDeviceAddressInfo address_query = {.sType = VK_STRUCTURE_TYPE_BUFFER_DEVICE_ADDRESS_INFO, .buffer = buffer};
    VkDeviceAddress base = vkGetBufferDeviceAddress(device, &address_query);
    CHECK(base && base % 16 == 0);

    const uint32_t elements[] = {24, 48, 12, 6, 3};
    for (unsigned offset = 0; offset <= 4; offset += 4) {
        VkDescriptorAddressInfoEXT address = {
            .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_ADDRESS_INFO_EXT, .address = base + offset, .range = 48,
        };
        VkDescriptorGetInfoEXT info = {
            .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_GET_INFO_EXT, .type = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,
            .data.pStorageBuffer = &address,
        };
        uint32_t packed[82];
        memset(packed, 0xcc, sizeof(packed));
        get_descriptor(device, &info, descriptors.storageBufferDescriptorSize, packed + 1);
        CHECK(packed[0] == 0xcccccccc && packed[81] == 0xcccccccc);
        for (unsigned slot = 0; slot < 5; slot++) {
            CHECK(packed[1 + slot * 16] == (uint32_t)(base + offset));
            CHECK(packed[3 + slot * 16] == elements[slot]);
        }
    }
    puts("five descriptor slots preserve the byte address and expected element counts");

    VkDescriptorSetLayoutBinding bindings[] = {
        {.binding = 0, .descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,
         .descriptorCount = 2, .stageFlags = VK_SHADER_STAGE_COMPUTE_BIT},
        {.binding = 1, .descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,
         .descriptorCount = 1, .stageFlags = VK_SHADER_STAGE_COMPUTE_BIT},
    };
    VkDescriptorSetLayoutCreateInfo layout_create = {
        .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO,
        .flags = VK_DESCRIPTOR_SET_LAYOUT_CREATE_DESCRIPTOR_BUFFER_BIT_EXT,
        .bindingCount = 2, .pBindings = bindings,
    };
    VkDescriptorSetLayout layout;
    VK(vkCreateDescriptorSetLayout(device, &layout_create, NULL, &layout));
    VkDeviceSize first, second;
    get_offset(device, layout, 0, &first);
    get_offset(device, layout, 1, &second);
    CHECK(second - first == 640);
    printf("storage descriptor array uses a 320-byte stride\n");

    uint32_t spirv[1024];
    FILE *file = fopen("ssbo-smoke.spv", "rb");
    CHECK(file);
    size_t words = fread(spirv, sizeof(uint32_t), 1024, file);
    CHECK(words > 0 && feof(file));
    fclose(file);
    VkShaderModuleCreateInfo module_create = {
        .sType = VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO, .pCode = spirv,
        .codeSize = words * sizeof(uint32_t),
    };
    VkShaderModule module;
    VK(vkCreateShaderModule(device, &module_create, NULL, &module));
    VkPipelineLayoutCreateInfo pipeline_layout_create = {
        .sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO, .setLayoutCount = 1, .pSetLayouts = &layout,
    };
    VkPipelineLayout pipeline_layout;
    VK(vkCreatePipelineLayout(device, &pipeline_layout_create, NULL, &pipeline_layout));
    VkComputePipelineCreateInfo pipeline_create = {
        .sType = VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO,
        .flags = VK_PIPELINE_CREATE_DESCRIPTOR_BUFFER_BIT_EXT, .layout = pipeline_layout,
        .stage = {.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,
                  .stage = VK_SHADER_STAGE_COMPUTE_BIT, .module = module, .pName = "main"},
    };
    VkPipeline pipeline;
    VK(vkCreateComputePipelines(device, VK_NULL_HANDLE, 1, &pipeline_create, NULL, &pipeline));
    printf("Turnip compiled the indexed vec3 SSBO compute pipeline%s\n", robust2 ? " with robustness2" : "");
    vkDestroyPipeline(device, pipeline, NULL);
    vkDestroyPipelineLayout(device, pipeline_layout, NULL);
    vkDestroyShaderModule(device, module, NULL);
    vkDestroyDescriptorSetLayout(device, layout, NULL);
    vkDestroyBuffer(device, buffer, NULL);
    vkFreeMemory(device, memory, NULL);
    vkDestroyDevice(device, NULL);
    vkDestroyInstance(instance, NULL);
}
