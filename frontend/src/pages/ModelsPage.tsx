/** 设备分类与型号管理：资产目录维护。 */

import { useMemo, useState } from "react";
import {
  App as AntApp,
  Button,
  Card,
  Form,
  Input,
  Modal,
  Select,
  Space,
  Table,
  Tabs,
} from "antd";
import type { TableProps } from "antd";

import {
  assetMasterApi,
  type AssetCategory,
  type DeviceModel,
} from "../api/assetMaster";
import { errorMessage } from "../api/client";
import { useQuery } from "../api/useQuery";

export default function ModelsPage() {
  const { message } = AntApp.useApp();
  const [tab, setTab] = useState("models");
  const [modelPage, setModelPage] = useState(1);
  const [categoryPage, setCategoryPage] = useState(1);
  const [modelKeyword, setModelKeyword] = useState("");
  const [categoryKeyword, setCategoryKeyword] = useState("");
  const [categoryFilter, setCategoryFilter] = useState<string | undefined>();
  const [modelModalOpen, setModelModalOpen] = useState(false);
  const [categoryModalOpen, setCategoryModalOpen] = useState(false);
  const [editingModel, setEditingModel] = useState<DeviceModel | null>(null);
  const [editingCategory, setEditingCategory] = useState<AssetCategory | null>(null);
  const [modelForm] = Form.useForm();
  const [categoryForm] = Form.useForm();

  const models = useQuery(
    () =>
      assetMasterApi.listModels({
        page: modelPage,
        page_size: 10,
        keyword: modelKeyword,
        category_id: categoryFilter,
      }),
    [modelPage, modelKeyword, categoryFilter],
  );
  const categories = useQuery(
    () =>
      assetMasterApi.listCategories({
        page: categoryPage,
        page_size: 10,
        keyword: categoryKeyword,
      }),
    [categoryPage, categoryKeyword],
  );
  const options = useQuery(() => assetMasterApi.modelOptions(), []);

  const categoryOptions = (options.data?.categories ?? []).map((item) => ({
    value: item.id,
    label: `${item.code} ${item.name}`,
  }));

  const modelColumns = useMemo<TableProps<DeviceModel>["columns"]>(
    () => [
      { title: "厂商", dataIndex: "vendor", width: 180 },
      { title: "型号", dataIndex: "model" },
      { title: "设备分类", dataIndex: "category_name", width: 160 },
      { title: "资产数", dataIndex: "asset_count", width: 90 },
      {
        title: "操作",
        width: 100,
        render: (_, record) => (
          <Button
            type="link"
            size="small"
            onClick={() => {
              setEditingModel(record);
              modelForm.setFieldsValue(record);
              setModelModalOpen(true);
            }}
          >
            编辑
          </Button>
        ),
      },
    ],
    [modelForm],
  );

  const categoryColumns = useMemo<TableProps<AssetCategory>["columns"]>(
    () => [
      { title: "分类编码", dataIndex: "code", width: 160 },
      { title: "分类名称", dataIndex: "name" },
      { title: "型号数", dataIndex: "model_count", width: 90 },
      { title: "资产数", dataIndex: "asset_count", width: 90 },
      {
        title: "操作",
        width: 100,
        render: (_, record) => (
          <Button
            type="link"
            size="small"
            onClick={() => {
              setEditingCategory(record);
              categoryForm.setFieldsValue(record);
              setCategoryModalOpen(true);
            }}
          >
            编辑
          </Button>
        ),
      },
    ],
    [categoryForm],
  );

  async function submitModel() {
    try {
      const values = await modelForm.validateFields();
      if (editingModel) {
        await assetMasterApi.updateModel(editingModel.id, values);
        message.success("型号已更新");
      } else {
        await assetMasterApi.createModel(values);
        message.success("型号已创建");
      }
      setModelModalOpen(false);
      models.reload();
      options.reload();
    } catch (error) {
      if (error instanceof Error) {
        message.error(errorMessage(error));
      }
    }
  }

  async function submitCategory() {
    try {
      const values = await categoryForm.validateFields();
      if (editingCategory) {
        await assetMasterApi.updateCategory(editingCategory.id, values);
        message.success("分类已更新");
      } else {
        await assetMasterApi.createCategory(values);
        message.success("分类已创建");
      }
      setCategoryModalOpen(false);
      categories.reload();
      options.reload();
    } catch (error) {
      if (error instanceof Error) {
        message.error(errorMessage(error));
      }
    }
  }

  return (
    <Card
      title="设备分类与型号"
      extra={
        <Button
          type="primary"
          onClick={() => {
            if (tab === "models") {
              setEditingModel(null);
              modelForm.resetFields();
              setModelModalOpen(true);
            } else {
              setEditingCategory(null);
              categoryForm.resetFields();
              setCategoryModalOpen(true);
            }
          }}
        >
          新建{tab === "models" ? "型号" : "分类"}
        </Button>
      }
    >
      <Tabs
        activeKey={tab}
        onChange={setTab}
        items={[
          {
            key: "models",
            label: "设备型号",
            children: (
              <Space direction="vertical" style={{ width: "100%" }} size="middle">
                <Space wrap>
                  <Input.Search
                    allowClear
                    placeholder="按厂商或型号搜索"
                    style={{ width: 260 }}
                    onSearch={(value) => {
                      setModelPage(1);
                      setModelKeyword(value);
                    }}
                  />
                  <Select
                    allowClear
                    placeholder="按分类筛选"
                    style={{ width: 200 }}
                    options={categoryOptions}
                    value={categoryFilter}
                    onChange={(value) => {
                      setModelPage(1);
                      setCategoryFilter(value);
                    }}
                  />
                </Space>
                <Table
                  rowKey="id"
                  size="small"
                  loading={models.loading}
                  columns={modelColumns}
                  dataSource={models.data?.items ?? []}
                  pagination={{
                    current: modelPage,
                    pageSize: 10,
                    total: models.data?.total ?? 0,
                    onChange: setModelPage,
                  }}
                />
              </Space>
            ),
          },
          {
            key: "categories",
            label: "设备分类",
            children: (
              <Space direction="vertical" style={{ width: "100%" }} size="middle">
                <Input.Search
                  allowClear
                  placeholder="按编码或名称搜索分类"
                  style={{ width: 260 }}
                  onSearch={(value) => {
                    setCategoryPage(1);
                    setCategoryKeyword(value);
                  }}
                />
                <Table
                  rowKey="id"
                  size="small"
                  loading={categories.loading}
                  columns={categoryColumns}
                  dataSource={categories.data?.items ?? []}
                  pagination={{
                    current: categoryPage,
                    pageSize: 10,
                    total: categories.data?.total ?? 0,
                    onChange: setCategoryPage,
                  }}
                />
              </Space>
            ),
          },
        ]}
      />

      <Modal
        title={editingModel ? "编辑型号" : "新建型号"}
        open={modelModalOpen}
        onCancel={() => setModelModalOpen(false)}
        onOk={submitModel}
        destroyOnHidden
      >
        <Form form={modelForm} layout="vertical">
          <Form.Item name="vendor" label="厂商" rules={[{ required: true, message: "请输入厂商" }]}>
            <Input />
          </Form.Item>
          <Form.Item name="model" label="型号" rules={[{ required: true, message: "请输入型号" }]}>
            <Input />
          </Form.Item>
          <Form.Item name="category_id" label="设备分类">
            <Select allowClear options={categoryOptions} />
          </Form.Item>
          <Form.Item name="description" label="说明">
            <Input.TextArea rows={2} maxLength={500} />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title={editingCategory ? "编辑分类" : "新建分类"}
        open={categoryModalOpen}
        onCancel={() => setCategoryModalOpen(false)}
        onOk={submitCategory}
        destroyOnHidden
      >
        <Form form={categoryForm} layout="vertical">
          {!editingCategory && (
            <Form.Item
              name="code"
              label="分类编码"
              rules={[{ required: true, message: "请输入分类编码" }]}
            >
              <Input placeholder="例如 NETWORK" />
            </Form.Item>
          )}
          <Form.Item name="name" label="分类名称" rules={[{ required: true, message: "请输入名称" }]}>
            <Input />
          </Form.Item>
          <Form.Item name="parent_id" label="上级分类">
            <Select
              allowClear
              options={(options.data?.categories ?? []).map((item) => ({
                value: item.id,
                label: `${item.code} ${item.name}`,
              }))}
            />
          </Form.Item>
          <Form.Item name="description" label="说明">
            <Input.TextArea rows={2} maxLength={500} />
          </Form.Item>
        </Form>
      </Modal>
    </Card>
  );
}
