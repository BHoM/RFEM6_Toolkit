/*
 * This file is part of the Buildings and Habitats object Model (BHoM)
 * Copyright (c) 2015 - 2027, the respective contributors. All rights reserved.
 *
 * Each contributor holds copyright over their respective contributions.
 * The project versioning (Git) records all such contribution source information.
 *
 *
 * The BHoM is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Lesser General Public License as published by
 * the Free Software Foundation, either version 3.0 of the License, or
 * (at your option) any later version.
 *
 * The BHoM is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
 * GNU Lesser General Public License for more details.
 *
 * You should have received a copy of the GNU Lesser General Public License
 * along with this code. If not, see <https://www.gnu.org/licenses/lgpl-3.0.html>.
 */
using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;

using BH.oM.Adapter;
using BH.oM.Base;
using BH.oM.Geometry;
using BH.oM.Structure.Elements;
using BH.Engine.Adapter;
using BH.Engine.Base;
using BH.Engine.Geometry;

using BH.oM.Adapters.RFEM6.Fragments;
using BH.oM.Adapters.RFEM6.Fragments.Enums;
using BH.oM.Adapters.RFEM6.IntermediateDatastructure.Geometry;
using BH.Engine.Adapters.RFEM6;
using StructureCore = Dlubal.Api.Rfem.StructureCore;

namespace BH.Adapter.RFEM6
{
    public static partial class Convert
    {
        public static StructureCore.Member ToRFEM6(this Bar bar)
        {
            RFEMMemberData memberData = bar.FindFragment<RFEMMemberData>();
            int sectionNo = bar.SectionProperty?.GetRFEM6ID() ?? 0;
            bool isRigid = bar.SectionProperty == null || memberData?.MemberType == "Rigid";
            StructureCore.Member rfMember = new StructureCore.Member()
            {
                No = bar.GetRFEM6ID(),
                Type = isRigid
                    ? StructureCore.Member.Types.Type.Rigid
                    : bar.FEAType.ToRFEM6(),
                Line = bar.FindFragment<RFEMLine>()?.GetRFEM6ID() ?? 0,
            };

            if (sectionNo > 0)
            {
                rfMember.CrossSectionStart = sectionNo;
                rfMember.CrossSectionEnd = sectionNo;
            }

            ApplyMemberRotationFromBar(rfMember, bar, memberData);
            ApplyNodesOnMember(rfMember, bar, memberData);

            string comment = bar.ToRFEM6Comment();
            if (comment != null)
                rfMember.Comment = comment;

            return rfMember;
        }

        private static void ApplyMemberRotationFromBar(StructureCore.Member rfMember, Bar bar, RFEMMemberData memberData)
        {
            int helpNodeNo = memberData?.RotationHelpNode?.GetRFEM6ID() ?? 0;
            if (helpNodeNo > 0)
            {
                rfMember.RotationHelpNode = helpNodeNo;
                rfMember.RotationSpecificationType = StructureCore.Member.Types.RotationSpecificationType.ToNode;
                rfMember.RotationPlaneType = memberData.RotationPlane == MemberRotationPlane.XZ
                    ? StructureCore.Member.Types.RotationPlaneType.RotationPlaneXz
                    : StructureCore.Member.Types.RotationPlaneType.RotationPlaneXy;
                rfMember.IsRotated = true;
                return;
            }

            // BHoM OrientationAngle and RFEM member rotation_angle are both radians.
            double rotationAngleRadians = bar.OrientationAngle;
            rfMember.RotationAngle = rotationAngleRadians;

            bool isRotated = Math.Abs(rotationAngleRadians) > BH.oM.Geometry.Tolerance.Angle;
            rfMember.IsRotated = isRotated;
            if (isRotated)
                rfMember.RotationSpecificationType = StructureCore.Member.Types.RotationSpecificationType.ByAngle;
        }

        // Puts the nodes back on the member table. They stay off the line, so the bar is not split into extra members.
        private static void ApplyNodesOnMember(StructureCore.Member rfMember, Bar bar, RFEMMemberData memberData)
        {
            if (memberData?.NodesOnMember == null || memberData.NodesOnMember.Count == 0)
                return;
            if (bar.Start?.Position == null || bar.End?.Position == null)
                return;

            Vector axis = bar.End.Position - bar.Start.Position;
            double lengthSquared = axis == null ? 0 : axis.SquareLength();

            // A new member leaves this table unset. Creating the rows without it throws.
            StructureCore.Member.Types.NodesOnMemberAssignmentTable assignment = new StructureCore.Member.Types.NodesOnMemberAssignmentTable();
            int rowNo = 1;
            foreach (Node node in memberData.NodesOnMember)
            {
                int nodeNo = node?.GetRFEM6ID() ?? 0;
                if (nodeNo <= 0 || node.Position == null)
                    continue;

                double fromStart = 0;
                if (lengthSquared > BH.oM.Geometry.Tolerance.Distance * BH.oM.Geometry.Tolerance.Distance)
                {
                    Vector toNode = node.Position - bar.Start.Position;
                    fromStart = toNode.DotProduct(axis) / lengthSquared;
                    if (fromStart < 0)
                        fromStart = 0;
                    if (fromStart > 1)
                        fromStart = 1;
                }

                assignment.Rows.Add(new StructureCore.Member.Types.NodesOnMemberAssignmentRow
                {
                    No = rowNo++,
                    Node = nodeNo,
                    Reference = StructureCore.Member.Types.NodesOnMemberAssignmentRow.Types.Reference.L,
                    FromStart = fromStart,
                    FromEnd = 1 - fromStart,
                });
            }

            if (assignment.Rows.Count == 0)
                return;

            rfMember.NodesOnMemberDefinitionType = StructureCore.Member.Types.NodesOnMemberDefinitionType.Table;
            rfMember.NodesOnMemberAssignment = assignment;
        }

    }
}




