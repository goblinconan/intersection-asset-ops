/** 备件库存（P4）：备件目录、仓库、库存明细与出入库流水。 */

import { useState } from "react";
import {
  App as AntApp,
  Button,
  Card,
  Form,
  Input,
  InputNumber,
  Modal,
  Select,
  Space,
  Statistic,
  Table,
  Tabs,
  Tag,
} from "antd";
import type { TableProps } from "antd";

import { errorMessage } from "../api/client";
import {
  inventoryApi,
  type SparePart,
  type StockItem,
  type StockMovement,
  type Warehouse,
} from "../api/inventory";
import { useQuery } from "../api/useQuery";
import { formatDateTime } from "../utils/format";

const MOVEMENT_TYPES = [
  { value: "INBOUND", label: "入库" },
  { value: "OUTBOUND", label: "出库" },
  { value: "ADJUST", label: "盘点" },
];

const MOVEMENT_COLOR: Record<string, string> = {
  INBOUND: "green",
  OUTBOUND: "orange",
  ADJUST: "blue",
};

const CATEGORIES = ["光模块", "电源", "板卡", "线缆", "终端", "其他"];

export default function InventoryPage() {
  const { message } = AntApp.useApp();
  const [tab, setTab] = useState("parts");
  const [partPage, setPartPage] = useState(1);
  const [partLowStock, setPartLowStock] = useState<string | undefined>();
  const [warehousePage, setWarehousePage] = useState(1);
  const [stockPage, setStockPage] = useState(1);
  const [stockWarehouse, setStockWarehouse] = useState<string | undefined>();
  const [movementPage, setMovementPage] = useState(1);
  const [movementType, setMovementType] = useState<string | undefined>();
  const [partOpen, setPartOpen] = useState(false);
  const [warehouseOpen, setWarehouseOpen] = useState(false);
  const [movementOpen, setMovementOpen] = useState<"INBOUND" | "OUTBOUND" | "ADJUST" | null>(null);
  const [partForm] = Form.useForm();
  const [warehouseForm] = Form.useForm();
  const [movementForm] = Form.useForm();

  const summary = useQuery(() => inventoryApi.summary(), []);
  const parts = useQuery(
    () =>
      inventoryApi.parts({
        page: partPage,
        page_size: 10,
        low_stock: partLowStock,
      }),
    [partPage, partLowStock],
  );
  const warehouses = useQuery(
    () => inventoryApi.warehouses({ page: warehousePage, page_size: 10 }),
    [warehousePage],
  );
  const stockItems = useQuery(
    () => inventoryApi.stockItems({ page: stockPage, page_size: 10, warehouse_id: stockWarehouse }),
    [stockPage, stockWarehouse],
  );
  const movements = useQuery(
    () => inventoryApi.movements({ page: movementPage, page_size: 10, movement_type: movementType }),
    [movementPage, movementType],
  );
  const partOptionsData = useQuery(() => inventoryApi.partOptions(), []);
  const warehouseOptionsData = useQuery(() => inventoryApi.warehouseOptions(), []);

  const partOptions = (partOptionsData.data ?? []).map((item) => ({
    value: item.id,
    label: `${item.code ?? ""} ${item.name ?? ""}`,
  }));
  const warehouseOptions = (warehouseOptionsData.data ?? []).map((item) => ({
    value: item.id,
    label: `${item.code ?? ""} ${item.name ?? ""}`,
  }));

  function refreshAll() {
    summary.reload();
    parts.reload();
    stockItems.reload();
    movements.reload();
  }

  async function submitPart() {
    try {
      const values = await partForm.validateFields();
      await inventoryApi.createPart(values);
      message.success("备件已创建");
      setPartOpen(false);
      partForm.resetFields();
      parts.reload();
      partOptionsData.reload();
      summary.reload();
    } catch (error) {
      if (error instanceof Error) message.error(errorMessage(error));
    }
  }

  async function submitWarehouse() {
    try {
      const values = await warehouseForm.validateFields();
      await inventoryApi.createWarehouse(values);
      message.success("仓库已创建");
      setWarehouseOpen(false);
      warehouseForm.resetFields();
      warehouses.reload();
      warehouseOptionsData.reload();
      summary.reload();
    } catch (error) {
      if (error instanceof Error) message.error(errorMessage(error));
    }
  }

  async function submitMovement() {
    if (!movementOpen) return;
    try {
      const values = await movementForm.validateFields();
      if (movementOpen === "INBOUND") await inventoryApi.inbound(values);
      else if (movementOpen === "OUTBOUND") await inventoryApi.outbound(values);
      else await inventoryApi.adjust(values);
      message.success("库存已更新");
      setMovementOpen(null);
      movementForm.resetFields();
      refreshAll();
    } catch (error) {
      if (error instanceof Error) message.error(errorMessage(error));
    }
  }

  async function togglePart(record: SparePart) {
    try {
      await inventoryApi.updatePart(record.id, {
        status: record.status === "ACTIVE" ? "DISABLED" : "ACTIVE",
      });
      parts.reload();
    } catch (error) {
      message.error(errorMessage(error));
    }
  }

  async function toggleWarehouse(record: Warehouse) {
    try {
      await inventoryApi.updateWarehouse(record.id, {
        status: record.status === "ACTIVE" ? "DISABLED" : "ACTIVE",
      });
      warehouses.reload();
      warehouseOptionsData.reload();
    } catch (error) {
      message.error(errorMessage(error));
    }
  }

  const partColumns: TableProps<SparePart>["columns"] = [
    { title: "编码", dataIndex: "code", width: 160 },
    { title: "名称", dataIndex: "name" },
    { title: "分类", dataIndex: "category", width: 100 },
    { title: "规格", dataIndex: "specification", ellipsis: true },
    { title: "单位", dataIndex: "unit", width: 70 },
    { title: "总库存", dataIndex: "total_quantity", width: 90 },
    { title: "安全库存", dataIndex: "min_stock", width: 90 },
    {
      title: "库存状态",
      dataIndex: "low_stock",
      width: 100,
      render: (value: boolean) =>
        value ? <Tag color="red">缺货</Tag> : <Tag color="green">正常</Tag>,
    },
    {
      title: "状态",
      dataIndex: "status",
      width: 80,
      render: (value: string) => (
        <Tag color={value === "ACTIVE" ? "green" : "default"}>
          {value === "ACTIVE" ? "启用" : "停用"}
        </Tag>
      ),
    },
    {
      title: "操作",
      width: 80,
      render: (_, record) => (
        <Button type="link" size="small" onClick={() => togglePart(record)}>
          {record.status === "ACTIVE" ? "停用" : "启用"}
        </Button>
      ),
    },
  ];

  const warehouseColumns: TableProps<Warehouse>["columns"] = [
    { title: "编码", dataIndex: "code", width: 150 },
    { title: "名称", dataIndex: "name" },
    { title: "负责人", dataIndex: "manager", width: 110 },
    { title: "备件种类", dataIndex: "item_count", width: 100 },
    { title: "库存总量", dataIndex: "total_quantity", width: 100 },
    {
      title: "状态",
      dataIndex: "status",
      width: 90,
      render: (value: string) => (
        <Tag color={value === "ACTIVE" ? "green" : "default"}>
          {value === "ACTIVE" ? "启用" : "停用"}
        </Tag>
      ),
    },
    {
      title: "操作",
      width: 90,
      render: (_, record) => (
        <Button type="link" size="small" onClick={() => toggleWarehouse(record)}>
          {record.status === "ACTIVE" ? "停用" : "启用"}
        </Button>
      ),
    },
  ];

  const stockColumns: TableProps<StockItem>["columns"] = [
    { title: "备件编码", dataIndex: "part_code", width: 160 },
    { title: "备件名称", dataIndex: "part_name" },
    { title: "仓库", dataIndex: "warehouse_name", width: 160 },
    { title: "数量", dataIndex: "quantity", width: 90 },
    { title: "单位", dataIndex: "unit", width: 70 },
    { title: "库位", dataIndex: "location", width: 120 },
    {
      title: "更新时间",
      dataIndex: "updated_at",
      width: 170,
      render: (value: string) => formatDateTime(value),
    },
  ];

  const movementColumns: TableProps<StockMovement>["columns"] = [
    { title: "备件", render: (_, record) => `${record.part_code ?? ""} ${record.part_name ?? ""}` },
    { title: "仓库", dataIndex: "warehouse_name", width: 140 },
    {
      title: "类型",
      dataIndex: "movement_type",
      width: 80,
      render: (value: string) => (
        <Tag color={MOVEMENT_COLOR[value]}>
          {MOVEMENT_TYPES.find((item) => item.value === value)?.label ?? value}
        </Tag>
      ),
    },
    { title: "变动数量", dataIndex: "quantity", width: 90 },
    {
      title: "变动前后",
      width: 110,
      render: (_, record) => `${record.before_quantity} → ${record.after_quantity}`,
    },
    { title: "关联工单", dataIndex: "work_order_code", width: 180 },
    { title: "操作人", dataIndex: "operator", width: 100 },
    {
      title: "时间",
      dataIndex: "occurred_at",
      width: 170,
      render: (value: string) => formatDateTime(value),
    },
  ];

  return (
    <Space direction="vertical" size="middle" style={{ width: "100%" }}>
      <Card title="库存总览">
        <Space size="large" wrap>
          <Statistic title="备件种类" value={summary.data?.parts ?? 0} />
          <Statistic title="启用仓库" value={summary.data?.warehouses ?? 0} />
          <Statistic title="库存总量" value={summary.data?.total_quantity ?? 0} />
          <Statistic
            title="缺货备件"
            value={summary.data?.low_stock ?? 0}
            valueStyle={{ color: "#cf1322" }}
          />
          <Statistic title="今日出入库" value={summary.data?.movements_today ?? 0} />
        </Space>
      </Card>

      <Card>
        <Tabs
          activeKey={tab}
          onChange={setTab}
          items={[
            {
              key: "parts",
              label: "备件目录",
              children: (
                <Space direction="vertical" size="middle" style={{ width: "100%" }}>
                  <Space wrap style={{ justifyContent: "space-between", width: "100%" }}>
                    <Select
                      allowClear
                      placeholder="库存状态"
                      style={{ width: 150 }}
                      options={[
                        { value: "true", label: "仅缺货" },
                        { value: "false", label: "库存正常" },
                      ]}
                      value={partLowStock}
                      onChange={(value) => {
                        setPartPage(1);
                        setPartLowStock(value);
                      }}
                    />
                    <Button
                      type="primary"
                      onClick={() => {
                        partForm.resetFields();
                        partForm.setFieldsValue({ unit: "个", min_stock: 10 });
                        setPartOpen(true);
                      }}
                    >
                      新建备件
                    </Button>
                  </Space>
                  <Table
                    rowKey="id"
                    size="small"
                    loading={parts.loading}
                    columns={partColumns}
                    dataSource={parts.data?.items ?? []}
                    pagination={{
                      current: partPage,
                      pageSize: 10,
                      total: parts.data?.total ?? 0,
                      onChange: setPartPage,
                    }}
                  />
                </Space>
              ),
            },
            {
              key: "warehouses",
              label: "仓库",
              children: (
                <Space direction="vertical" size="middle" style={{ width: "100%" }}>
                  <Space style={{ justifyContent: "flex-end", width: "100%" }}>
                    <Button
                      type="primary"
                      onClick={() => {
                        warehouseForm.resetFields();
                        setWarehouseOpen(true);
                      }}
                    >
                      新建仓库
                    </Button>
                  </Space>
                  <Table
                    rowKey="id"
                    size="small"
                    loading={warehouses.loading}
                    columns={warehouseColumns}
                    dataSource={warehouses.data?.items ?? []}
                    pagination={{
                      current: warehousePage,
                      pageSize: 10,
                      total: warehouses.data?.total ?? 0,
                      onChange: setWarehousePage,
                    }}
                  />
                </Space>
              ),
            },
            {
              key: "stock",
              label: "库存明细",
              children: (
                <Space direction="vertical" size="middle" style={{ width: "100%" }}>
                  <Select
                    allowClear
                    placeholder="按仓库筛选"
                    style={{ width: 220 }}
                    options={warehouseOptions}
                    value={stockWarehouse}
                    onChange={(value) => {
                      setStockPage(1);
                      setStockWarehouse(value);
                    }}
                  />
                  <Table
                    rowKey="id"
                    size="small"
                    loading={stockItems.loading}
                    columns={stockColumns}
                    dataSource={stockItems.data?.items ?? []}
                    pagination={{
                      current: stockPage,
                      pageSize: 10,
                      total: stockItems.data?.total ?? 0,
                      onChange: setStockPage,
                    }}
                  />
                </Space>
              ),
            },
            {
              key: "movements",
              label: "出入库流水",
              children: (
                <Space direction="vertical" size="middle" style={{ width: "100%" }}>
                  <Space wrap style={{ justifyContent: "space-between", width: "100%" }}>
                    <Select
                      allowClear
                      placeholder="按类型筛选"
                      style={{ width: 150 }}
                      options={MOVEMENT_TYPES}
                      value={movementType}
                      onChange={(value) => {
                        setMovementPage(1);
                        setMovementType(value);
                      }}
                    />
                    <Space>
                      <Button
                        onClick={() => {
                          movementForm.resetFields();
                          setMovementOpen("INBOUND");
                        }}
                      >
                        入库
                      </Button>
                      <Button
                        onClick={() => {
                          movementForm.resetFields();
                          setMovementOpen("OUTBOUND");
                        }}
                      >
                        出库
                      </Button>
                      <Button
                        type="primary"
                        onClick={() => {
                          movementForm.resetFields();
                          setMovementOpen("ADJUST");
                        }}
                      >
                        盘点
                      </Button>
                    </Space>
                  </Space>
                  <Table
                    rowKey="id"
                    size="small"
                    loading={movements.loading}
                    columns={movementColumns}
                    dataSource={movements.data?.items ?? []}
                    pagination={{
                      current: movementPage,
                      pageSize: 10,
                      total: movements.data?.total ?? 0,
                      onChange: setMovementPage,
                    }}
                  />
                </Space>
              ),
            },
          ]}
        />
      </Card>

      <Modal
        title="新建备件"
        open={partOpen}
        onCancel={() => setPartOpen(false)}
        onOk={submitPart}
        destroyOnHidden
      >
        <Form form={partForm} layout="vertical">
          <Form.Item name="code" label="编码" rules={[{ required: true, message: "请输入编码" }]}>
            <Input placeholder="例如 SFP-1000LX" maxLength={50} />
          </Form.Item>
          <Form.Item name="name" label="名称" rules={[{ required: true, message: "请输入名称" }]}>
            <Input maxLength={200} />
          </Form.Item>
          <Form.Item name="category" label="分类" rules={[{ required: true, message: "请选择分类" }]}>
            <Select
              options={CATEGORIES.map((item) => ({ value: item, label: item }))}
              showSearch
            />
          </Form.Item>
          <Form.Item name="specification" label="规格型号">
            <Input maxLength={200} />
          </Form.Item>
          <Form.Item name="unit" label="单位" rules={[{ required: true }]}>
            <Input maxLength={20} />
          </Form.Item>
          <Form.Item name="min_stock" label="安全库存">
            <InputNumber min={0} max={1000000} style={{ width: "100%" }} />
          </Form.Item>
          <Form.Item name="description" label="说明">
            <Input.TextArea rows={2} maxLength={500} />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title="新建仓库"
        open={warehouseOpen}
        onCancel={() => setWarehouseOpen(false)}
        onOk={submitWarehouse}
        destroyOnHidden
      >
        <Form form={warehouseForm} layout="vertical">
          <Form.Item name="code" label="编码" rules={[{ required: true, message: "请输入编码" }]}>
            <Input placeholder="例如 MAIN" maxLength={50} />
          </Form.Item>
          <Form.Item name="name" label="名称" rules={[{ required: true, message: "请输入名称" }]}>
            <Input maxLength={200} />
          </Form.Item>
          <Form.Item name="manager" label="负责人">
            <Input maxLength={100} />
          </Form.Item>
          <Form.Item name="description" label="说明">
            <Input.TextArea rows={2} maxLength={500} />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title={
          movementOpen === "INBOUND"
            ? "备件入库"
            : movementOpen === "OUTBOUND"
              ? "备件出库"
              : "库存盘点"
        }
        open={movementOpen !== null}
        onCancel={() => setMovementOpen(null)}
        onOk={submitMovement}
        destroyOnHidden
      >
        <Form form={movementForm} layout="vertical">
          <Form.Item name="part_id" label="备件" rules={[{ required: true, message: "请选择备件" }]}>
            <Select showSearch optionFilterProp="label" options={partOptions} />
          </Form.Item>
          <Form.Item name="warehouse_id" label="仓库" rules={[{ required: true, message: "请选择仓库" }]}>
            <Select showSearch optionFilterProp="label" options={warehouseOptions} />
          </Form.Item>
          <Form.Item
            name="quantity"
            label={movementOpen === "ADJUST" ? "目标库存" : "数量"}
            rules={[{ required: true, message: "请输入数量" }]}
          >
            <InputNumber min={movementOpen === "ADJUST" ? 0 : 1} max={1000000} style={{ width: "100%" }} />
          </Form.Item>
          <Form.Item name="remark" label="备注">
            <Input.TextArea rows={2} maxLength={500} />
          </Form.Item>
        </Form>
      </Modal>
    </Space>
  );
}
